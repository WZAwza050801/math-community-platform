"""Topic assignments reviewed against the question statement and its source."""

from typing import NamedTuple


class TopicAssignment(NamedTuple):
    source_sha256: str
    arxiv: str
    evidence: str
    tags: tuple[str, ...]


TOPIC_ASSIGNMENTS = {
    'kakeya-geometric-harmonic-analysis': {
        'op-2026-000076': TopicAssignment(
            'c2f32b856976f9cb1f70d814a5d9c41ae20df8ebb7afa0ba9cc21deab946c0ac', '2210.09581',
            '题面完整陈述欧氏 Kakeya 集的满 Hausdorff 与 Minkowski 维数猜想，并交代黏性特例。',
            ('Kakeya 集', 'Hausdorff 维数', 'Minkowski 维数')),
        'op-2026-000416': TopicAssignment(
            '0e7d0de758339b6dfb8a177b76ea22b5eddcb6b203e57e314350689bb140160d', '1704.07210',
            '题面具体列出三维 Kakeya 集的维数、极大函数和 X 射线估计。',
            ('Kakeya 集', '极大函数', 'X 射线估计')),
        'op-2026-000834': TopicAssignment(
            'cc20c5d7590409dc3dd29fce2ff7c7c9c778d73e360373fbcefe0edfc481124e', '2210.09581',
            '题面陈述黏性 Kakeya 证明中用到的离散估计，并给出复数域类比的反例。',
            ('黏性 Kakeya', '离散几何估计', '复数域反例')),
        'op-2026-000969': TopicAssignment(
            '324a1b97c68ca856bec21399deb4ffbc6522b96a5135214cda0285f933422e2e', '2210.09581',
            '题面给出黏性 Kakeya 集的定义及各维数下的满维猜想。',
            ('黏性 Kakeya', 'Hausdorff 维数', 'Minkowski 维数')),
        'op-2026-001983': TopicAssignment(
            '8693959b48d4190377b94078291caad9826734bd589378e6cf0972c06c076f53', '2401.12337',
            '题面直接问三维 Kakeya 集的 Hausdorff 维数与填充维数相等时，是否必为 3。',
            ('Kakeya 集', '几何测度论', 'Hausdorff 维数', '填充维数')),
        'op-2026-002785': TopicAssignment(
            'ef566dea67cbc98e5b7891de43a59d1e94079f2b57efe13902d956eb63483162', '2401.12337',
            '原文定理 1.4 给出三维 Kakeya 集在两种维数稳定相等条件下的满维结果。',
            ('Kakeya 集', '几何测度论', 'Hausdorff 维数', '填充维数')),
        'op-2026-003291': TopicAssignment(
            'fc3cbed402f33a6a4b9c20faa755cb2e0589fe4e34548cdce39efe42408048f9', '2210.09581',
            '题面明确陈述 Kakeya 极大函数猜想，对方向分离的细管族给出范数估计。',
            ('Kakeya 极大函数', '管束估计')),
        'op-2026-003423': TopicAssignment(
            'a410dcc8cf734912bbc5bccadc20a61b8dfc7f5f46bf659be3e67f720a069ae7', '2401.12337',
            '原文定理 1.2 确定三维 Kakeya 集的 Assouad 维数等于 3。',
            ('Kakeya 集', '几何测度论', 'Assouad 维数')),
        'op-2026-003816': TopicAssignment(
            '73f3308643c2c63eef46603c63e6559f1da24583b9800dcebf1b6d951d6d9f6f', '2210.09581',
            '题面明确提出接近最小维数的 Kakeya 集是否近似黏性的猜想。',
            ('Kakeya 集', '黏性 Kakeya', 'Hausdorff 维数')),
        'op-2026-004914': TopicAssignment(
            '1b7bd05c732994ee571a32e715581805514301cd161fefd2b6238296420126c9', 'math/0105266',
            '题面提出锥面傅里叶限制的混合范数问题，原文指出软 Kakeya 管束估计的局限。',
            ('傅里叶限制', '锥面', 'Kakeya 管束估计')),
        'op-2026-006917': TopicAssignment(
            '99644e67ac830a9403ad5f4760226ddca860baa4302a50f0527b1d7e7223b269', 'math/0509262',
            '原文猜想 1.8 对横截管族提出多线性 Kakeya 端点估计。',
            ('多线性 Kakeya', '管束估计', '端点问题')),
        'op-2026-007979': TopicAssignment(
            '8d17601b39172d7205e96ee923430825001e09665faedc7991e5ca72747bc0dc', 'math/0509262',
            '原文备注 6.6 讨论能否去掉变系数多线性 Kakeya 估计中的尺度损失。',
            ('多线性 Kakeya', '变系数估计', '管束估计')),
        'op-2026-011571': TopicAssignment(
            '2acc325328a39d75d10eef0e7af441830ac03bbcd93513743d2dcd128815a76e', '0803.2336',
            '原文给出有限域 Kakeya 集含每个方向直线的定义，并证明其大小下界。',
            ('有限域 Kakeya', '有限域', '组合几何')),
    },
}
