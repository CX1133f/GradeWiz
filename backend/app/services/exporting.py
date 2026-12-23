"""成绩单 CSV 导出（UTF-8 BOM，Excel 中文正常）。"""

import csv
import io
import re
import urllib.parse

from fastapi.responses import StreamingResponse

from .scorebook import score_rows


def scores_csv(title: str, records: list[dict], fallback: str) -> StreamingResponse:
    question_nos, rows = score_rows(records)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["学生姓名", "学号", "答卷文件", "得分", "满分", "得分率%", "正确率%", "确认状态"]
                    + [f"第{no}题" for no in question_nos] + ["错误类型"])
    for row in rows:
        writer.writerow([
            row["student_name"], row["student_no"], row["file_name"],
            row["score"] if row["score"] is not None else "", row["max_score"],
            row["score_rate"] if row["score_rate"] is not None else "",
            row["accuracy"] if row["accuracy"] is not None else "",
            "已确认" if row["confirmed"] else "待复核",
            *row["question_scores"], row["errors"],
        ])
    filename = re.sub(r'[\\/:*?"<>|]', "_", title) or fallback
    output = io.BytesIO(buf.getvalue().encode("utf-8-sig"))
    return StreamingResponse(
        output, media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{urllib.parse.quote(filename + '-成绩单.csv')}"},
    )