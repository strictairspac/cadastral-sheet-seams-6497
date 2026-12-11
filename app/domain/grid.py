from dataclasses import dataclass


def int_coord(value):
    if type(value) is not int or not -1000000 <= value <= 1000000:
        raise ValueError("坐标须为整数米")
    return value


def rectangle(value):
    if not isinstance(value, list) or len(value) != 4:
        raise ValueError("边界须为四坐标")
    west, south, east, north = (int_coord(part) for part in value)
    if west >= east or south >= north:
        raise ValueError("矩形范围无效")
    return west, south, east, north


def overlap(a, b):
    return max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))


@dataclass(frozen=True)
class Sheet:
    id: str
    edition: int
    bounds: tuple[int, int, int, int]
    seams: dict
    public: bool

    @classmethod
    def parse(cls, row):
        edition = row["edition"]
        seams = row["seams"]
        if type(edition) is not int or edition <= 0 or not isinstance(seams, dict):
            raise ValueError("图幅版本不合法")
        if any(side not in {"W", "E", "N", "S"} or not isinstance(value, str) or not value for side, value in seams.items()):
            raise ValueError("接边检验码格式错误")
        if type(row["public"]) is not bool:
            raise ValueError("公开状态不明")
        return cls(row["id"], edition, rectangle(row["bounds"]), dict(seams), row["public"])


def adjacency(a, b):
    if max(a[1], b[1]) < min(a[3], b[3]):
        if a[2] == b[0]:
            return "E", "W"
        if a[0] == b[2]:
            return "W", "E"
    if max(a[0], b[0]) < min(a[2], b[2]):
        if a[3] == b[1]:
            return "N", "S"
        if a[1] == b[3]:
            return "S", "N"
    return None


def seam_problems(sheet, peers):
    problems = []
    for peer in peers:
        if peer.id == sheet.id:
            continue
        sides = adjacency(sheet.bounds, peer.bounds)
        if sides:
            side, other = sides
            if not sheet.seams.get(side) or sheet.seams[side] != peer.seams.get(other):
                problems.append({"peer": peer.id, "side": side, "edition": peer.edition})
    return sorted(problems, key=lambda issue: issue["peer"])
