from .grid import Sheet, overlap, rectangle, seam_problems


def evaluate(query, records, policy, context):
    region = rectangle(query.get("bounds"))
    requested = (region[2] - region[0]) * (region[3] - region[1])
    coherent = query.get("require_seam_match", True)
    if type(coherent) is not bool:
        raise ValueError("接边要求须为布尔值")
    limit = query.get("limit", policy["max_sheets"])
    if type(limit) is not int or not 1 <= limit <= 25:
        raise ValueError("图幅数量超限")
    sheets = []
    invalid = 0
    for row in records:
        try:
            sheet = Sheet.parse(row)
        except (ValueError, KeyError, TypeError):
            invalid += 1
            continue
        if sheet.public:
            sheets.append(sheet)
    hits, held = [], []
    for sheet in sheets:
        cover = overlap(region, sheet.bounds)
        if not cover:
            continue
        trouble = seam_problems(sheet, sheets)
        if trouble and coherent:
            held.append({"id": sheet.id, "issues": trouble})
            continue
        hits.append({"id": sheet.id, "bounds": list(sheet.bounds), "edition": sheet.edition,
                     "covered_square_metres": cover, "uncovered_square_metres": requested - cover,
                     "seam_issues": trouble, "mapping_grid": policy["grid_name"]})
    hits.sort(key=lambda item: (-item["covered_square_metres"], -item["edition"], item["id"]))
    held.sort(key=lambda item: item["id"])
    return {"items": hits[:limit], "withheld": held, "malformed_sheets": invalid,
            "requested_square_metres": requested,
            "status": "matched" if hits else "check_seams" if held else "no_coverage"}
