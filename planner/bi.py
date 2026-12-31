"""Generate offline, cross-filterable PBIR pages and a reproducible Desktop archive.
Visual helpers adapted from WBoxian/Cainiao-Pickup-Analytics.
"""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import NAMESPACE_URL, uuid5
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from .metrics import ENTITY, MEASURES, SLUG, semantic
from .publish import SITE

FABRIC = "https://developer.microsoft.com/json-schemas/fabric/"
REPORT = "item/report/definition/"
BLUE = "#1746B5"
INK = "#112744"
GRAY = "#96A8BE"
MUTED = "#506580"
PAPER = "#FFFFFF"
SAND = "#EDF3FC"
FONT = "Microsoft YaHei"
COLORS = {
    "独立仓满足率": "#C9702F",
    "固定采购满足率": "#618ABD",
    "动态补货满足率": BLUE,
    "基线 WAPE": "#C9702F",
    "分层预测 WAPE": BLUE,
    "原采购量": "#90A8C6",
    "动态采购量": BLUE,
}


def dump(path, obj, compact=False):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(
        json.dumps(
            obj,
            ensure_ascii=False,
            indent=None if compact else 2,
            separators=(",", ":") if compact else None,
        )
        + "\n",
        encoding="utf8",
        newline="\n",
    )


def schema(path, schema_version, **props):
    return {"$schema": FABRIC + path + "/" + schema_version + "/schema.json", **props}


def lit(x):
    if isinstance(x, str):
        value = "'" + x.replace("'", "''") + "'"
    elif isinstance(x, bool):
        value = str(x).lower()
    else:
        value = str(x) + "D"
    return {"expr": {"Literal": {"Value": value}}}


def color(hex_code):
    return {"solid": {"color": lit(hex_code)}}


def style(**kw):
    return [{"properties": kw}]


def default_style(**kw):
    return [{"properties": kw, "selector": {"id": "default"}}]


def field(name):
    return {
        ("Measure" if name in MEASURES else "Column"): {
            "Expression": {"SourceRef": {"Entity": ENTITY[name]}},
            "Property": name,
        }
    }


def project(name):
    return {"field": field(name), "queryRef": f"{ENTITY[name]}.{name}", "nativeQueryRef": name}


def bind(sort=None, **roles):
    query = {
        "queryState": {
            k: {"projections": [project(v) for v in fields]} for k, fields in roles.items()
        }
    }
    if sort:
        key, desc = sort
        query["sortDefinition"] = {
            "sort": [
                {
                    "field": field(key),
                    "direction": "Descending" if desc else "Ascending",
                }
            ]
        }
    return query


def background(shade=PAPER):
    return style(show=lit(True), color=color(shade), transparency=lit(0))


def titled(name):
    return {
        "title": style(
            show=lit(True),
            text=lit(name),
            fontSize=lit(15),
            bold=lit(True),
            fontFamily=lit(FONT),
            fontColor=color(INK),
            alignment=lit("left"),
        ),
        "background": background(),
        "padding": style(left=lit(10), right=lit(10), top=lit(6), bottom=lit(8)),
    }


def textbox(text, size, fg=INK, bold=False):
    run = {
        "value": text,
        "textStyle": {
            "fontFamily": FONT,
            "fontSize": f"{size}px",
            "color": fg,
            "fontWeight": "bold" if bold else "normal",
        },
    }
    return {
        "visualType": "textbox",
        "objects": {"general": style(paragraphs=[{"textRuns": [run]}])},
        "visualContainerObjects": {"background": background()},
    }


def score(name, size, highlight=True):
    objects = {
        "value": default_style(
            labelDisplayUnits=lit(1),
            fontSize=lit(size),
            fontFamily=lit("Segoe UI Semibold"),
            bold=lit(True),
            fontColor=color(BLUE if highlight else INK),
        ),
        "label": default_style(fontSize=lit(13), fontFamily=lit(FONT), fontColor=color(MUTED)),
        "outline": default_style(show=lit(False)),
        "fillCustom": default_style(
            show=lit(True), fillColor=color(PAPER), transparency=lit(0)
        ),
        "cardCalloutArea": style(
            show=lit(True),
            backgroundFillColor=color(PAPER),
            backgroundTransparency=lit(0),
        ),
        "padding": default_style(paddingUniform=lit(0)),
        "layout": default_style(
            paddingUniform=lit(0),
            backgroundShow=lit(True),
            backgroundFillColor=color(PAPER),
        ),
    }
    return {
        "visualType": "cardVisual",
        "query": bind(Data=[name]),
        "objects": objects,
        "visualContainerObjects": {"background": background()},
    }


def chart(kind, title, dimension, measures, rank=None):
    points = (
        style(defaultColor=color(BLUE))
        if len(measures) == 1
        else [
            {
                "properties": {"fill": color(COLORS[m])},
                "selector": {"metadata": f"{ENTITY[m]}.{m}"},
            }
            for m in measures
        ]
    )
    objects = {
        "dataPoint": points,
        "legend": style(
            show=lit(len(measures) > 1),
            position=lit("Top"),
            showTitle=lit(False),
            fontSize=lit(11),
            labelColor=color(INK),
        ),
        "valueAxis": style(
            showAxisTitle=lit(False),
            labelColor=color(MUTED),
            fontSize=lit(11),
            gridlineColor=color("#DFE6EF"),
            labelDisplayUnits=lit(1),
            start=lit(0),
        ),
        "categoryAxis": style(
            showAxisTitle=lit(False),
            labelColor=color(INK),
            fontSize=lit(11),
            axisType=lit("Scalar" if dimension == "周次" else "Categorical"),
        ),
    }
    if kind not in ["lineChart", "barChart"]:
        objects["labels"] = style(
            show=lit(True), labelDisplayUnits=lit(1), fontSize=lit(11), color=color(INK)
        )
    return {
        "visualType": kind,
        "query": bind(sort=(rank or dimension, bool(rank)), Category=[dimension], Y=measures),
        "objects": objects,
        "visualContainerObjects": titled(title),
    }


def detail(title, names, sort):
    return {
        "visualType": "tableEx",
        "query": bind(sort=sort, Values=names),
        "objects": {
            "columnHeaders": style(
                autoSizeColumnWidth=lit(True),
                columnAdjustment=lit("growToFit"),
                fontColor=color(INK),
                backColor=color(SAND),
                outlineColor=color(GRAY),
                fontSize=lit(11),
                bold=lit(True),
            ),
            "values": style(
                fontSize=lit(11),
                fontColorPrimary=color(INK),
                backColorPrimary=color(PAPER),
                backColorSecondary=color("#F5F7FA"),
            ),
            "total": style(
                fontColor=color(INK), backColor=color(SAND), outlineColor=color(GRAY)
            ),
            "grid": style(
                rowPadding=lit(2),
                gridVertical=lit(False),
                outlineColor=color(GRAY),
                gridHorizontalColor=color("#DFE5ED"),
            ),
        },
        "visualContainerObjects": titled(title),
    }


def selector(name):
    return {
        "visualType": "slicer",
        "query": bind(Values=[name]),
        "objects": {
            "data": style(mode=lit("Dropdown")),
            "header": style(
                show=lit(True),
                text=lit("选择" + name),
                fontColor=color(MUTED),
            ),
            "items": style(fontColor=color(INK), background=color(PAPER)),
        },
        "visualContainerObjects": {"background": background()},
    }


def page(folder, seq, title, summary, footer, filters, cards):
    key = f"{seq:020x}"
    root = folder / "pages" / key
    dump(
        root / "page.json",
        schema(
            REPORT + "page",
            "2.1.0",
            name=key,
            displayName=f"0{seq}  ·  {title}",
            displayOption="FitToPage",
            height=960,
            width=1440,
            objects={"background": style(color=color(PAPER), transparency=lit(0))},
        ),
    )

    def add(n, x, y, width, height, visual):
        name = f"{seq:04x}{n:016x}"
        dump(
            root / "visuals" / name / "visual.json",
            schema(
                REPORT + "visualContainer",
                "2.9.0",
                name=name,
                position={
                    "x": x,
                    "y": y,
                    "z": n * 1000,
                    "width": width,
                    "height": height,
                    "tabOrder": n * 1000,
                },
                visual=visual,
            ),
        )

    add(1, 27, 12, 990, 52, textbox("跨境库存计划      /      " + title, 27, INK, True))
    add(2, 28, 66, 1000, 42, textbox(summary, 15, MUTED))
    for i, field in enumerate(filters):
        add(3 + i, 1208 - i * 204, 20, 188, 76, selector(field))
    add(5, 28, 910, 1385, 45, textbox("UCI  Online Retail II     /     " + footer, 13, MUTED))
    for i, name in enumerate(cards):
        add(6 + i, 28 + i * 347, 114, 333, 112, score(name, 32, i in (1, 3)))
    if seq == 1:
        add(
            10,
            28,
            250,
            780,
            345,
            chart(
                "lineChart",
                "逐周件数满足率",
                "周次",
                ["独立仓满足率", "固定采购满足率", "动态补货满足率"],
            ),
        )
        add(
            11,
            830,
            250,
            576,
            345,
            chart(
                "clusteredBarChart",
                "滚动补货的采购增量    ·    件",
                "市场",
                ["原采购量", "动态采购量"],
            ),
        )
        add(
            12,
            28,
            620,
            1378,
            267,
            detail(
                "分仓核对    ·    固定采购组每周沿用独立仓采购单，其余两组分别滚动下单",
                [
                    "市场",
                    "需求件数",
                    "独立仓满足率",
                    "固定采购满足率",
                    "固定采购少缺",
                    "动态补货满足率",
                    "代发给他仓",
                    "从他仓代发",
                    "平均现货",
                ],
                ("需求件数", True),
            ),
        )
    elif seq == 2:
        add(
            10,
            28,
            250,
            780,
            310,
            chart(
                "lineChart",
                "未来四周单品误差    ·    按预测起点",
                "起始日",
                ["基线 WAPE", "分层预测 WAPE"],
            ),
        )
        add(
            11,
            830,
            250,
            576,
            637,
            chart(
                "clusteredBarChart",
                "十种方法留出期对比    ·    越低越好",
                "预测方法",
                ["单品 WAPE"],
            ),
        )
        add(
            12,
            28,
            583,
            780,
            304,
            detail(
                "误差复核    ·    选择预测起始日查看单个窗口",
                ["起始日", "基线 WAPE", "分层预测 WAPE", "误差降幅"],
                ("起始日", False),
            ),
        )
    else:
        add(
            10,
            28,
            250,
            610,
            282,
            chart(
                "clusteredColumnChart",
                "分仓建议采购量    ·    件",
                "仓库",
                ["建议采购"],
                "建议采购",
            ),
        )
        add(
            11,
            662,
            250,
            744,
            282,
            chart(
                "clusteredColumnChart", "按销售额和波动分层    ·    件", "分层", ["建议采购"]
            ),
        )
        add(
            12,
            28,
            555,
            1378,
            332,
            detail(
                "本周补货清单    ·    缺口按周均需求和在途到货周估算，需另行核对代发或催货",
                [
                    "SKU",
                    "品名",
                    "仓库",
                    "分层",
                    "现货",
                    "在途",
                    "未来四周预测",
                    "目标库存",
                    "补货申请",
                    "建议采购",
                    "到货前缺口",
                ],
                ("建议采购", True),
            ),
        )
    return key


def generate(folder):
    report = folder / f"{SLUG}.Report"
    model = folder / f"{SLUG}.SemanticModel"
    definition = report / "definition"
    dump(
        folder / f"{SLUG}.pbip",
        schema(
            "pbip/pbipProperties",
            "1.0.0",
            version="1.0",
            artifacts=[{"report": {"path": report.name}}],
            settings={"enableAutoRecovery": True},
        ),
    )
    for root, kind in [(report, "Report"), (model, "SemanticModel")]:
        ident = str(
            uuid5(
                NAMESPACE_URL,
                "https://github.com/WBoxian/CrossBorder-Inventory-Planner/" + kind,
            )
        )
        dump(
            root / ".platform",
            schema(
                "gitIntegration/platformProperties",
                "2.0.0",
                metadata={"type": kind, "displayName": "跨境电商需求预测与多仓库存优化"},
                config={"version": "2.0", "logicalId": ident},
            ),
        )
    dump(
        model / "definition.pbism",
        schema(
            "item/semanticModel/definitionProperties",
            "1.0.0",
            version="1.0",
            settings={},
        ),
    )
    dump(model / "model.bim", semantic(), compact=True)
    dump(
        report / "definition.pbir",
        schema(
            "item/report/definitionProperties",
            "2.0.0",
            version="4.0",
            datasetReference={"byPath": {"path": "../" + model.name}},
        ),
    )
    dump(
        definition / "version.json",
        schema(REPORT + "versionMetadata", "1.0.0", version="2.0.0"),
    )
    dump(
        definition / "report.json",
        schema(
            REPORT + "report",
            "3.3.0",
            themeCollection={},
            settings={
                "useStylableVisualContainerHeader": True,
                "useEnhancedTooltips": True,
            },
        ),
    )

    pages = [
        page(
            definition,
            1,
            "四仓履约",
            "2011.06.06 – 12.04    ·    同一段历史销量下，比较独立备货、固定采购跨仓代发与动态补货。",
            "以销量代理需求。仓网和采购均为模拟，满足率按件数计算。后两组可跨仓代发，动态补货可能增加采购。",
            ["市场", "周次"],
            ["需求件数", "独立仓满足率", "固定采购满足率", "动态补货满足率"],
        ),
        page(
            definition,
            2,
            "需求预测",
            "每周预测未来四周。先合并四仓的同款商品，再计算 SKU 绝对误差总和占实际总量的比例。",
            "窗口重叠。验证期选定 39 周商品份额模型，基线为近 8 周均值。留出期仅复核，不按结果重新挑选模型。",
            ["起始日"],
            ["滚动窗口", "基线 WAPE", "分层预测 WAPE", "误差降幅"],
        ),
        page(
            definition,
            3,
            "补货计划",
            "2011.12.05 决策    ·    预计 2011.12.26 到货，库存上限含在途，筛选后仅展示原分配量。",
            "动态补货末期快照。销售额分为 A、B、C 三档，波动由 X 到 Z 递增。建议数量仅供模拟，未实际下单。",
            ["仓库", "分层"],
            ["现货", "在途", "补货申请", "建议采购"],
        ),
    ]
    dump(
        definition / "pages" / "pages.json",
        schema(
            REPORT + "pagesMetadata",
            "1.1.0",
            pageOrder=pages,
            activePageName=pages[0],
        ),
    )


NOTE = """跨境库存计划   |   Power BI Desktop

完整解压，在近期 Power BI Desktop 中打开 CrossBorder-Inventory.pbip。
点击「主页 → 刷新」，载入内嵌汇总数据。无需指定外部数据路径。
工作簿含履约、预测、采购三个独立页面。看板与全部公式可在下方仓库复核。
https://github.com/WBoxian/CrossBorder-Inventory-Planner

D. Chen (2012). Online Retail II. UCI Machine Learning Repository.
https://doi.org/10.24432/C5CG6D  ·  CC BY 4.0  ·  https://creativecommons.org/licenses/by/4.0/
源数据已清洗、聚合、分层并用于回测，仓库与补货是模拟情景。
"""


def package(destination=SITE / (SLUG + ".zip")):
    destination.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        generate(folder)
        (folder / "README.txt").write_bytes(NOTE.encode("utf8"))
        with ZipFile(destination, "w") as archive:
            for path in sorted(folder.rglob("*")):
                if path.is_file():
                    name = path.relative_to(folder).as_posix()
                    archive.writestr(ZipInfo(name), path.read_bytes(), ZIP_DEFLATED)


if __name__ == "__main__":
    package()
