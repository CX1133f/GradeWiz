"""生成虚构演示答卷图片（纯本地绘制，不含任何真实学生信息）。

同时返回每题作答区域的归一化坐标，供切块模板与批阅痕迹演示使用。
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

WIDTH, HEIGHT = 1240, 1754
MARGIN = 90
FONT_CANDIDATES = [
    "C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/simhei.ttf",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/System/Library/Fonts/PingFang.ttc",
]


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    candidates = (["C:/Windows/Fonts/msyhbd.ttc"] if bold else []) + FONT_CANDIDATES
    for path in candidates:
        if Path(path).is_file():
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
    return ImageFont.load_default()


def render_sheet(path: str | Path, *, title: str, student_name: str, student_no: str,
                 questions: list[dict]) -> list[dict]:
    """绘制一张答卷：questions = [{no, stem, answer, max_score}]，返回答题区域坐标。"""
    image = Image.new("RGB", (WIDTH, HEIGHT), "#fdfdfb")
    draw = ImageDraw.Draw(image)
    title_font, body_font, answer_font, small_font = _font(38, True), _font(27), _font(29), _font(22)

    draw.text((MARGIN, 64), title, font=title_font, fill="#1a1a1a")
    draw.line([(MARGIN, 122), (WIDTH - MARGIN, 122)], fill="#9aa0a6", width=2)
    draw.text((MARGIN, 146), f"姓名：{student_name}", font=body_font, fill="#2b3a67")
    draw.text((MARGIN + 420, 146), f"学号：{student_no}", font=body_font, fill="#2b3a67")
    draw.text((WIDTH - MARGIN - 200, 146), "班级：三年级(1)班", font=small_font, fill="#5f6368")

    y = 220
    regions = []
    for q in questions:
        stem_lines = _wrap(draw, f"{q['no']}. {q['stem']}（{q['max_score']}分）", body_font, WIDTH - 2 * MARGIN)
        top = y
        for line in stem_lines:
            draw.text((MARGIN, y), line, font=body_font, fill="#1a1a1a")
            y += 40
        y += 12
        answer_top = y
        for line in _wrap(draw, q["answer"], answer_font, WIDTH - 2 * MARGIN - 40):
            draw.text((MARGIN + 30, y), line, font=answer_font, fill="#1f4fa8")
            y += 42
        y += 18
        draw.line([(MARGIN, y), (WIDTH - MARGIN, y)], fill="#e3e5e8", width=1)
        y += 26
        regions.append({
            "question_no": str(q["no"]),
            "page_index": 1,
            "x": round(MARGIN / WIDTH, 4),
            "y": round(top / HEIGHT, 4),
            "w": round((WIDTH - 2 * MARGIN) / WIDTH, 4),
            "h": round((y - top - 26) / HEIGHT, 4),
            "answer_top": round(answer_top / HEIGHT, 4),
        })
    draw.text((MARGIN, HEIGHT - 70), "（演示数据 · 由脚本本地绘制，非真实学生答卷）", font=small_font, fill="#9aa0a6")
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    image.save(path, format="PNG")
    return regions


def _wrap(draw: ImageDraw.ImageDraw, text: str, font, max_width: int) -> list[str]:
    lines, current = [], ""
    for char in text:
        if draw.textlength(current + char, font=font) > max_width and current:
            lines.append(current)
            current = char
        else:
            current += char
    if current:
        lines.append(current)
    return lines