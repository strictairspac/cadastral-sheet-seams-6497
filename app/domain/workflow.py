from .grid import Sheet, adjacency, seam_problems


def apply(command, payload, records, policy, context):
    index = {row["id"]: row for row in records}
    key = payload.get("sheet")
    if not isinstance(key, str) or key not in index:
        raise ValueError("图幅不存在")
    current = index[key]
    sheet = Sheet.parse(current)
    edition = payload.get("edition")
    if type(edition) is not int or edition != sheet.edition + 1:
        raise ValueError("图幅须按连续版次发布")
    notice = payload.get("notice")
    if not isinstance(notice, str) or len(notice.strip()) < 3:
        raise ValueError("须提供校核公告号")
    if command == "withdraw_sheet":
        return {"changes": [{**current, "edition": edition, "withdrawn": True, "notice": notice}],
                "response": {"sheet": key, "withdrawn_edition": edition}}
    if command == "correct_seam":
        side, other_key = payload.get("side"), payload.get("peer")
        if not isinstance(other_key, str) or other_key not in index or other_key == key:
            raise ValueError("相邻图幅不存在")
        other = Sheet.parse(index[other_key])
        relation = adjacency(sheet.bounds, other.bounds)
        if not relation or relation[0] != side or not other.public:
            raise ValueError("校核边与相邻图幅不相接")
        peer_edition = payload.get("peer_edition")
        if type(peer_edition) is not int or peer_edition != other.edition:
            raise ValueError("相邻图幅已换版")
        reference = other.seams.get(relation[1])
        if not reference:
            raise ValueError("相邻校核码缺失")
        updated = {**current, "seams": {**sheet.seams, side: reference}, "edition": edition, "notice": notice}
        peers = [Sheet.parse(row) for row in records if row.get("public") is True and row["id"] != key]
        return {"changes": [updated], "response": {"sheet": key, "edition": edition, "unresolved": seam_problems(Sheet.parse(updated), peers)}}
    raise ValueError("未知图幅操作")
