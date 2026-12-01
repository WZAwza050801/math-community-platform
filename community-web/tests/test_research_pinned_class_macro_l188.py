import pytest

from scripts import research_pinned_class_macro_l188 as worker


CLASS=r'''
\LoadClass{article}
\RequirePackage{amsmath}
\renewcommand{\S}{\mathbb{S}}
\newcommand{\D}{\mathbb{D}}
\def\Homeo{\mathrm{Homeo}}
\def\FHomeo{\mathrm{FHomeo}}
\def\Cal{\mathrm{Cal}}
'''
MAIN=r'\documentclass{c0PFH}\begin{document}Here is $\Homeo(\D)$.\end{document}'


def test_class_definitions_come_from_unique_global_declarations():
    assert worker.class_definitions(CLASS,MAIN,[])=={
        r'\D':r'\mathbb{D}',r'\Homeo':r'\mathrm{Homeo}',
        r'\FHomeo':r'\mathrm{FHomeo}',r'\Cal':r'\mathrm{Cal}',r'\S':r'{\mathbb{S}}'}


@pytest.mark.parametrize('cls,main,inputs',[
    (CLASS+'\n'+r'\def\Homeo{X}',MAIN,[]),
    (CLASS.replace(r'\mathrm{Homeo}',r'\mathrm{Other}'),MAIN,[]),
    (CLASS.replace(r'\mathbb{S}',r'\mathcal{S}'),MAIN,[]),
    (CLASS+'\n'+r'\RequirePackage{late}',MAIN,[]),
    (CLASS.replace(r'\def\Cal',r'\iftrue\def\Cal'),MAIN,[]),
    (CLASS,MAIN+'\n'+r'\def\Homeo{X}',[]),
    (CLASS,MAIN,[r'\let\D=\Other']),
    (CLASS,MAIN,[r'\def\mathrm#1{X}']),
])
def test_class_rejects_ambiguous_or_changed_definitions(cls,main,inputs):
    with pytest.raises(ValueError):worker.class_definitions(cls,main,inputs)
