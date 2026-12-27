"""Shared study areas for campus browsing. The two-digit prefixes are MSC classes."""
from site_app.trial_catalog_fields import RESEARCH_FIELDS

AREAS = {
    'number-theory': ('数论', {'11':'数论与算术几何'}),
    'algebra': ('代数与群论', {'12':'域论', '13':'交换代数', '15':'线性与多重线性代数', '16':'结合环与代数',
                            '17':'非结合代数', '18':'范畴论', '19':'K 理论', '20':'群论', '22':'拓扑群'}),
    'geometry': ('几何与拓扑', {'14':'代数几何', '51':'几何基础', '52':'凸几何与离散几何', '53':'微分几何',
                              '54':'一般拓扑', '55':'代数拓扑', '57':'流形与胞腔复形', '58':'流形上的分析'}),
    'analysis': ('分析与函数论', {'26':'实分析', '28':'测度与积分', '30':'单复变函数', '31':'位势论',
                                '32':'多复变函数', '33':'特殊函数', '39':'差分与函数方程', '41':'逼近论',
                                '44':'积分变换', '45':'积分方程', '46':'泛函分析', '47':'算子理论'}),
    'harmonic-analysis': ('调和分析', {'42':'傅里叶分析', '43':'抽象调和分析'}),
    'dynamics': ('微分方程与动力系统', {'34':'常微分方程', '35':'偏微分方程', '37':'动力系统', '49':'变分与最优控制'}),
    'probability': ('概率与统计', {'60':'概率论与随机过程', '62':'统计学'}),
    'discrete': ('组合与离散数学', {'03':'数理逻辑与基础', '05':'组合与图论', '06':'序与格', '08':'一般代数系统',
                                  '68':'计算机科学', '94':'信息与通信'}),
    'applications': ('应用数学与数学物理', {'65':'数值分析', '70':'质点与系统力学', '74':'固体力学',
                                        '76':'流体力学', '78':'光学与电磁理论', '80':'热力学', '81':'量子理论',
                                        '82':'统计力学', '83':'相对论', '85':'天文学', '86':'地球物理',
                                        '90':'运筹与优化', '91':'博弈与经济', '92':'生物数学', '93':'系统与控制'}),
}

FIELDS = {key: dict(label=label, subfields={'msc-'+code: (name, (code,)) for code,name in classes.items()})
          for key,(label,classes) in AREAS.items()}
FIELDS['harmonic-analysis']['subfields'].update(RESEARCH_FIELDS['harmonic-analysis']['subfields'])
AREA_BY_CODE = {code: key for key,(_,classes) in AREAS.items() for code in classes}


def related(codes):
    return list(dict.fromkeys(AREA_BY_CODE[code[:2]] for code in codes if code[:2] in AREA_BY_CODE))


def keywords(codes):
    return ' '.join([AREAS[key][0] for key in related(codes)] +
                    [AREAS[AREA_BY_CODE[c[:2]]][1][c[:2]] for c in codes if c[:2] in AREA_BY_CODE])


def public_areas(db):
    return {slug for slug, in db.execute("SELECT slug FROM communities WHERE visibility='public'") if slug in AREAS}
