"""Source-verified follow-up for the second projection formula in one draft."""
from contextlib import contextmanager

from scripts import research_source_pictograph_repair_l188 as worker

PAPER_EVIDENCE = (r'\mathrm{vol}(P \varphi(B),\omega_0^k|_V) \geq \pi^k' + '\n' +
                  r'\mathrm{vol}(P \varphi(z+rB),\omega^2_0|_V) \geq \pi^2 r^4')


@contextmanager
def profile():
    original = worker.CASES, worker.SOURCE_ANCHORS, worker.PAPER_EVIDENCE, worker.MACHINE_KINDS
    worker.CASES = {'op-2026-003919': ('1504.05258', {r'P^*\phi(z + rB)': r'P \phi(z + rB)'})}
    worker.SOURCE_ANCHORS = {'op-2026-003919': 'vol(P*phi(z+rB), omega_0'}
    worker.PAPER_EVIDENCE = {'1504.05258': PAPER_EVIDENCE}
    worker.MACHINE_KINDS = worker.MACHINE_KINDS | {worker.KIND}
    try:
        yield
    finally:
        worker.CASES, worker.SOURCE_ANCHORS, worker.PAPER_EVIDENCE, worker.MACHINE_KINDS = original


if __name__ == '__main__':
    with profile():
        worker.main()
