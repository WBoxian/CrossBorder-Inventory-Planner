"""Power BI import model. Each page uses one independent mart at its native grain."""

import csv
import json
import zlib
from base64 import b64encode

from .forecast import NAMES
from .publish import CN
from .study import MART

SLUG = "CrossBorder-Inventory"
COUNT, PCT = "#,0", "0.0%"
TABLES = {"weekly": "履约", "forecast": "预测", "orders": "采购"}
DIMS = {
    "weekly": {"week": "周次", "date": "周一", "hub": "市场"},
    "forecast": {"date": "起始日", "method": "预测方法"},
    "orders": {"sku": "SKU", "name": "品名", "hub": "仓库", "segment": "分层"},
}
TEXT = {"hub", "date", "method", "sku", "name", "segment"}
FLOAT = {"forecast", "unit_retail", "base4", "plan4", "base_error", "plan_error", "error"}

DAX = {
    "weekly": {
        "需求件数": ("SUM('履约'[units])", COUNT),
        "独立仓缺货": ("SUM('履约'[base_miss])", COUNT),
        "固定采购缺货": ("SUM('履约'[fixed_miss])", COUNT),
        "动态补货缺货": ("SUM('履约'[plan_miss])", COUNT),
        **{
            k + "满足率": (f"DIVIDE([需求件数] - [{k}缺货], [需求件数])", PCT)
            for k in ("独立仓", "固定采购", "动态补货")
        },
        "固定采购少缺": ("[独立仓缺货] - [固定采购缺货]", COUNT),
        "原采购量": ("SUM('履约'[fixed_purchase])", COUNT),
        "动态采购量": ("SUM('履约'[purchase])", COUNT),
        "平均现货": (
            "DIVIDE(SUM('履约'[plan_stock2]), 2 * DISTINCTCOUNT('履约'[周次]))",
            COUNT,
        ),
        "代发给他仓": ("SUM('履约'[sent])", COUNT),
        "从他仓代发": ("SUM('履约'[received])", COUNT),
    },
    "forecast": {
        "滚动窗口": ("DISTINCTCOUNT('预测'[起始日])", COUNT),
        "单品 WAPE": ("DIVIDE(SUM('预测'[error]), SUM('预测'[actual]))", PCT),
        "基线 WAPE": (f"""CALCULATE([单品 WAPE], '预测'[预测方法] = "{NAMES["ma8"]}")""", PCT),
        "分层预测 WAPE": (
            f"""CALCULATE([单品 WAPE], '预测'[预测方法] = "{NAMES["mix39"]}")""",
            PCT,
        ),
        "误差降幅": ("DIVIDE([基线 WAPE] - [分层预测 WAPE], [基线 WAPE])", PCT),
    },
    "orders": {
        "现货": ("SUM('采购'[on_hand])", COUNT),
        "在途": ("SUM('采购'[in_transit])", COUNT),
        "未来四周预测": ("SUM('采购'[forecast])", "#,0.0"),
        "目标库存": ("SUM('采购'[reorder_to])", COUNT),
        "补货申请": ("SUM('采购'[request])", COUNT),
        "建议采购": ("SUM('采购'[buy])", COUNT),
        "历史缺货": ("SUM('采购'[lost])", COUNT),
        "到货前缺口": ("SUM('采购'[gap])", COUNT),
    },
}
ENTITY = {field: TABLES[k] for k in TABLES for field in (*DIMS[k].values(), *DAX[k])}
MEASURES = {name for m in DAX.values() for name in m}


def query(path, columns, key):
    """Embed only published CSV. M reads raw DEFLATE, without a zlib header."""
    packed = zlib.compress(path.read_bytes(), level=9, wbits=-15)
    data = b64encode(packed).decode()
    types = ", ".join(
        '{"'
        + name
        + '", '
        + ("type number" if name in FLOAT or name in NAMES else "Int64.Type")
        + "}"
        for name in columns
        if name not in TEXT
    )
    code = [
        "let",
        f'    Bytes = Binary.Decompress(Binary.FromText("{data}", BinaryEncoding.Base64), Compression.Deflate),',
        '    Raw = Csv.Document(Bytes, [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),',
        "    Rows = Table.PromoteHeaders(Raw, [PromoteAllScalars=true]),",
        '    Nulls = Table.ReplaceValue(Rows,"",null,Replacer.ReplaceValue,Table.ColumnNames(Rows)),',
        "    Types = Table.TransformColumnTypes(Nulls, {" + types + '}, "en-US"),',
    ]
    names, field, source = CN, "hub", "Types"
    if key == "forecast":
        names, field, source = NAMES, "method", "Methods"
        code.append(
            '    Methods = Table.UnpivotOtherColumns(Types, {"date","actual"}, "method", "error"),'
        )
    mapping = ", ".join(f'{k}="{v}"' for k, v in names.items())
    return [
        *code,
        "    Labels = [" + mapping + "],",
        "    Result = Table.TransformColumns("
        + source
        + ', {{"'
        + field
        + '", each Record.Field(Labels, _), type text}})',
        "in",
        "    Result",
    ]


def table(key):
    path = MART / (key + ".csv")
    with path.open(encoding="utf8") as f:
        raw = next(csv.reader(f))
    columns = ["date", "actual", "method", "error"] if key == "forecast" else raw
    return {
        "name": TABLES[key],
        "columns": [
            {
                "name": DIMS[key].get(c, c),
                "sourceColumn": c,
                "dataType": "string" if c in TEXT else "double" if c in FLOAT else "int64",
                "summarizeBy": "none",
                "isHidden": c not in DIMS[key],
            }
            for c in columns
        ],
        "measures": [
            {"name": name, "expression": expr, "formatString": fmt}
            for name, (expr, fmt) in DAX[key].items()
        ],
        "partitions": [
            {
                "name": TABLES[key],
                "mode": "import",
                "source": {"type": "m", "expression": query(path, raw, key)},
            }
        ],
    }


def semantic():
    return {
        "name": SLUG,
        "compatibilityLevel": 1601,
        "model": {
            "culture": "zh-CN",
            "defaultPowerBIDataSourceVersion": "powerBI_V3",
            "sourceQueryCulture": "zh-CN",
            "tables": [table(k) for k in TABLES],
            "annotations": [
                {
                    "name": "PBI_QueryOrder",
                    "value": json.dumps(list(TABLES.values()), ensure_ascii=False),
                }
            ],
        },
    }
