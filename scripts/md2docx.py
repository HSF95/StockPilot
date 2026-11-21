#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Markdown -> Word(.docx) 转换工具

依赖 pandoc 3.x。首次运行会自动生成中文排版模板（A4、正文宋体小四、1.5 倍行距、
标题微软雅黑），之后复用。

用法:
    python scripts/md2docx.py docs/PRD.md
    python scripts/md2docx.py docs/PRD.md --out docs/PRD-v2.docx
    python scripts/md2docx.py docs/PRD.md --rebuild-template
"""

import argparse
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
TPL_DIR = BASE / "scripts" / "templates"
TPL = TPL_DIR / "reference-cn.docx"
RAW = TPL_DIR / "_pandoc-default.docx"

FONT_HEAD = "Microsoft YaHei"
FONT_HEAD_EA = "Microsoft YaHei"
FONT_BODY_EA = "\u5b8b\u4f53"          # 宋体
FONT_BODY_LATIN = "Calibri"
PAGE_W, PAGE_H = 11906, 16838            # A4, twips
MAR_TB, MAR_LR = 1440, 1800              # 上下 2.54cm, 左右 3.17cm


def run(cmd, **kw):
    return subprocess.run(cmd, check=True, capture_output=True, **kw)


def build_template(force=False):
    if TPL.exists() and not force:
        return TPL
    TPL_DIR.mkdir(parents=True, exist_ok=True)
    raw = run(["pandoc", "--print-default-data-file", "reference.docx"]).stdout
    RAW.write_bytes(raw)

    zin = zipfile.ZipFile(RAW)
    items = {n: zin.read(n) for n in zin.namelist()}
    zin.close()

    # 1. 主题字体：标题用微软雅黑，正文中文用宋体
    theme = items["word/theme/theme1.xml"].decode("utf-8")
    theme = re.sub(r'(<a:majorFont>\s*<a:latin typeface=")[^"]*(")',
                   r"\g<1>%s\g<2>" % FONT_HEAD, theme, count=1)
    theme = re.sub(r'(<a:majorFont>.*?<a:ea typeface=")[^"]*(")',
                   r"\g<1>%s\g<2>" % FONT_HEAD_EA, theme, count=1, flags=re.S)
    theme = re.sub(r'(<a:minorFont>\s*<a:latin typeface=")[^"]*(")',
                   r"\g<1>%s\g<2>" % FONT_BODY_LATIN, theme, count=1)
    theme = re.sub(r'(<a:minorFont>.*?<a:ea typeface=")[^"]*(")',
                   r"\g<1>%s\g<2>" % FONT_BODY_EA, theme, count=1, flags=re.S)
    items["word/theme/theme1.xml"] = theme.encode("utf-8")

    # 2. 段落默认：段后 8pt、1.5 倍行距
    styles = items["word/styles.xml"].decode("utf-8")
    styles = styles.replace(
        '<w:spacing w:after="200" />',
        '<w:spacing w:after="160" w:line="360" w:lineRule="auto" />',
    )

    # 表格单元格走 Compact 样式：10.5pt + 单倍行距，避免撑破版面
    def patch_compact(m):
        block = m.group(0)
        block = block.replace(
            '<w:spacing w:before="36" w:after="36" />',
            '<w:spacing w:before="36" w:after="36" w:line="240" w:lineRule="auto" />',
        )
        return block.replace(
            "</w:pPr>",
            '</w:pPr>\n    <w:rPr>\n      <w:sz w:val="21" />\n      <w:szCs w:val="21" />\n    </w:rPr>',
            1,
        )

    styles = re.sub(
        r'<w:style [^>]*w:styleId="Compact".*?</w:style>', patch_compact, styles, flags=re.S
    )
    items["word/styles.xml"] = styles.encode("utf-8")

    # 3. 页面：A4 + 页边距
    doc = items["word/document.xml"].decode("utf-8")
    sect = (
        '<w:sectPr><w:pgSz w:w="%d" w:h="%d"/>'
        '<w:pgMar w:top="%d" w:right="%d" w:bottom="%d" w:left="%d" '
        'w:header="851" w:footer="992" w:gutter="0"/>' % (PAGE_W, PAGE_H, MAR_TB, MAR_LR, MAR_TB, MAR_LR)
    )
    doc = doc.replace("<w:sectPr>", sect, 1)
    items["word/document.xml"] = doc.encode("utf-8")

    with zipfile.ZipFile(TPL, "w", zipfile.ZIP_DEFLATED) as zout:
        for name, data in items.items():
            zout.writestr(name, data)
    RAW.unlink(missing_ok=True)
    return TPL


def fix_tables(docx_path):
    """给表格补细边框，并把单元格字号压到 10.5pt，避免正文 12pt 撑破版面。"""
    tmp = docx_path.with_suffix(".tmp.docx")
    zin = zipfile.ZipFile(docx_path)
    items = {n: zin.read(n) for n in zin.namelist()}
    zin.close()

    name = "word/document.xml"
    xml = items[name].decode("utf-8")

    borders = (
        '<w:tblBorders>'
        '<w:top w:val="single" w:sz="4" w:space="0" w:color="BFBFBF"/>'
        '<w:left w:val="single" w:sz="4" w:space="0" w:color="BFBFBF"/>'
        '<w:bottom w:val="single" w:sz="4" w:space="0" w:color="BFBFBF"/>'
        '<w:right w:val="single" w:sz="4" w:space="0" w:color="BFBFBF"/>'
        '<w:insideH w:val="single" w:sz="4" w:space="0" w:color="BFBFBF"/>'
        '<w:insideV w:val="single" w:sz="4" w:space="0" w:color="BFBFBF"/>'
        '</w:tblBorders>'
    )

    def add_borders(m):
        block = m.group(0)
        if "w:tblBorders" in block:
            return block
        return block.replace("<w:tblPr>", "<w:tblPr>" + borders, 1)

    xml = re.sub(r"<w:tblPr>.*?</w:tblPr>", add_borders, xml, flags=re.S)
    items[name] = xml.encode("utf-8")

    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for n, data in items.items():
            zout.writestr(n, data)
    shutil.move(str(tmp), str(docx_path))


EMU_PER_INCH = 914400
IMG_CAP_OUT = int(5.5 * EMU_PER_INCH)   # 正文段落中的图片，版心 5.77in 留余量
IMG_CAP_IN = int(2.5 * EMU_PER_INCH)    # 表格单元格内的图片，按半栏算


def fit_images(docx_path):
    """把超宽图片缩到版心内。表格里的按半栏、表格外的按整栏，等比缩放。"""
    tmp = docx_path.with_suffix(".tmp.docx")
    zin = zipfile.ZipFile(docx_path)
    items = {n: zin.read(n) for n in zin.namelist()}
    zin.close()

    name = "word/document.xml"
    xml = items[name].decode("utf-8")

    def scale(block, cap):
        def repl(m):
            cx, cy = int(m.group("cx")), int(m.group("cy"))
            if cx <= cap:
                return m.group(0)
            return '<%s cx="%d" cy="%d"/>' % (m.group("tag"), cap, int(cy * cap / cx))

        return re.sub(
            r'<(?P<tag>wp:extent|a:ext) cx="(?P<cx>\d+)" cy="(?P<cy>\d+)"\s*/>', repl, block
        )

    # 用捕获组切分，偶数段在表格外，奇数段是表格本身
    parts = re.split(r"(<w:tbl>.*?</w:tbl>)", xml, flags=re.S)
    xml = "".join(
        scale(p, IMG_CAP_IN if i % 2 else IMG_CAP_OUT) for i, p in enumerate(parts)
    )
    items[name] = xml.encode("utf-8")

    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for n, data in items.items():
            zout.writestr(n, data)
    shutil.move(str(tmp), str(docx_path))


def convert(md_path, out_path=None, rebuild=False):
    md_path = Path(md_path).resolve()
    if not md_path.exists():
        sys.exit("找不到文件: %s" % md_path)
    out_path = Path(out_path).resolve() if out_path else md_path.with_suffix(".docx")
    if out_path.suffix.lower() != ".docx":
        sys.exit("输出文件必须是 .docx")

    tpl = build_template(force=rebuild)

    run([
        "pandoc", str(md_path),
        "-f", "gfm+tex_math_dollars",
        "-t", "docx",
        "--reference-doc", str(tpl),
        # pandoc 按工作目录解析图片相对路径，markdown 里的图片却是相对自己所在目录写的，
        # 不指定这个参数，从仓库根目录转换时图片会全部丢失
        "--resource-path", str(md_path.parent),
        "-o", str(out_path),
    ])
    fix_tables(out_path)
    fit_images(out_path)
    return out_path


def main():
    ap = argparse.ArgumentParser(description="Markdown 转 Word")
    ap.add_argument("source", help="Markdown 文件路径")
    ap.add_argument("--out", help="输出 docx 路径，默认同名同目录")
    ap.add_argument("--rebuild-template", action="store_true", help="强制重建中文模板")
    args = ap.parse_args()

    if not shutil.which("pandoc"):
        sys.exit("未找到 pandoc，请先安装: https://pandoc.org/installing.html")

    out = convert(args.source, args.out, args.rebuild_template)
    size = out.stat().st_size / 1024
    print("已生成: %s (%.1f KB)" % (out, size))


if __name__ == "__main__":
    main()
