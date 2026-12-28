"""Research directions in the member catalog, linked to MSC codes and topics."""

# The four 42A, 42B, 42C and 43A branches contain these 64 subject codes.
# https://zbmath.org/static/msc2020.pdf
RESEARCH_FIELDS = {
    'harmonic-analysis': {
        'label': '调和分析',
        'subfields': {
            'fourier-series': ('傅里叶级数、收敛与三角逼近', (
                '42A05', '42A10', '42A15', '42A16', '42A20', '42A24',
                '42A32', '42A63', '42A65', '42A70', '42B05', '42B08',
            )),
            'fourier-transforms': ('傅里叶变换、乘子与卷积', (
                '42A38', '42A45', '42A85', '42B10', '42B15',
            )),
            'kakeya-geometric-harmonic-analysis': ('Kakeya 与几何调和分析', ()),
            'singular-oscillatory-integrals': ('奇异积分与振荡积分', ('42A50', '42B20')),
            'maximal-functions': ('极大函数与 Littlewood–Paley 理论', ('42B25',)),
            'function-spaces': ('哈代空间与调和分析中的函数空间', ('42B30', '42B35')),
            'partial-differential-equations': ('调和分析与偏微分方程', ('42B37',)),
            'wavelets-and-frames': ('小波、框架与正交展开', (
                '42C05', '42C10', '42C15', '42C20', '42C25', '42C30', '42C40',
            )),
            'classical-topics': ('缺项级数、概率方法、概周期与正定函数', (
                '42A55', '42A61', '42A75', '42A82',
            )),
            'groups-and-measures': ('群上的测度、卷积代数与函数空间', (
                '43A05', '43A07', '43A10', '43A15', '43A17', '43A20', '43A22',
            )),
            'group-fourier-analysis': ('群上的傅里叶分析、对偶与谱综合', (
                '43A25', '43A30', '43A32', '43A35', '43A40',
                '43A45', '43A46', '43A50', '43A55', '43A60',
            )),
            'representations-and-spherical-functions': ('群表示、李群、齐性空间与球函数', (
                '43A62', '43A65', '43A70', '43A75', '43A77', '43A80', '43A85', '43A90',
            )),
            'other-topics': ('其他专题与未细分', ('42A99', '42B99', '42C99', '43A95', '43A99')),
        },
    },
}

MSC_LABELS = {
    '42A50': '共轭函数、共轭级数与奇异积分',
    '42B20': '奇异积分与振荡积分',
    '42B25': '极大函数与 Littlewood–Paley 理论',
}
