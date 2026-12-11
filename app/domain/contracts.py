PROFILE = {'title': '格埠地籍·公开图幅接边校核',
 'direction': '图幅增量校正与接边撤回',
 'summary': '地籍公开查询的值班员将制图室签发的更订图幅增量发布。查询穿过接边时必须先确认相邻图的同一边线校验码，否则把有关图幅留待复核。',
 'object': '公开地籍网格图幅及各边校验码和连续更订公告',
 'outcome': '含覆盖面积、当前图幅版次和相邻接边复核状态的公开图幅检索清单',
 'workflow': ['08:45 导入图幅 CS-12 至 CS-29。',
              '查询申请范围并计算覆盖面积。',
              '发现旧边码与生效相邻图幅不一致。',
              '根据校核公告修正接边且检查相邻版次。',
              '重跑同一区域供下载交接。']}

RECORDS = [{'id': 'CS-12', 'edition': 2, 'bounds': [0, 0, 100, 100], 'seams': {'E': 'boundary-v2'}, 'public': True},
 {'id': 'CS-13', 'edition': 4, 'bounds': [100, 0, 200, 100], 'seams': {'W': 'boundary-v3'}, 'public': True},
 {'id': 'CS-28', 'edition': 1, 'bounds': [400, 0, 500, 100], 'seams': {}, 'public': True},
 {'id': 'CS-29', 'edition': 1, 'bounds': [500, 100, 600, 200], 'seams': {}, 'public': False}]

POLICY = {'max_sheets': 8, 'grid_name': 'local-metric-24'}

OTHER_POLICY = {'max_sheets': 4, 'grid_name': 'local-metric-24'}

DEMOS = [({'bounds': [420, 1, 499, 80]}, 'CS-28'),
 ({'bounds': [10, 10, 70, 80]}, None),
 ({'bounds': [10, 10, 70, 80], 'require_seam_match': False}, 'CS-12')]

COMMANDS = {'correct_seam': '根据相邻图幅版次核校并更订接边。', 'withdraw_sheet': '凭更订公告撤回当前图幅。'}


WALKTHROUGH = {'dirty_status': 400, 'dirty_items': 0, 'expected_top': 'CS-12'}
