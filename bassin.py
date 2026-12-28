"""Les calculateurs de l'app : ils servent d'abord ce qu'on regarde, et repartent seuls si l'un d'eux tombe."""
import heapq, itertools, threading, multiprocessing as mp
from concurrent.futures import Future, ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool

# rang : 0 = ce qui est a l'ecran, 1 = normal, 2 = vignettes et analyses de fond
class Bassin:
    # pas de max_tasks_per_child : avec Python 3.12 le bassin se fige pour toujours quand un calculateur atteint sa limite
    def __init__(self, n, renouveler=600):
        self.n = max(1, n); self.renouveler = renouveler; self.v = threading.RLock(); self.file = []; self.suite = itertools.count()
        self.actifs = 0; self.faits = 0; self.ferme = False; self.gen = 0; self.ex = self._neuf()

    def _neuf(self): return ProcessPoolExecutor(self.n, mp_context=mp.get_context("spawn"))

    def submit(self, f, *a, rang=1):
        F = Future(); F.rang = rang
        with self.v:
            if self.ferme: raise RuntimeError("L'app se ferme.")
            heapq.heappush(self.file, (rang, next(self.suite), F, f, a, 0))
        self._suite(); return F

    def _suite(self):
        while True:
            with self.v:
                if self.ferme or not self.file or self.actifs >= self.n: return
                if self.faits >= self.renouveler:                # memoire rendue au Mac de temps en temps, quand personne ne travaille
                    if self.actifs: return
                    vieux, self.ex, self.faits = self.ex, self._neuf(), 0; self.gen += 1; vieux.shutdown(wait=False)
                x = heapq.heappop(self.file); F = x[2]
                if not F.running() and not F.set_running_or_notify_cancel(): continue
                g = self.gen
                try: j = self.ex.submit(x[3], *x[4])
                except (BrokenProcessPool, RuntimeError): self._refaire(g); heapq.heappush(self.file, x); continue
                self.actifs += 1; self.faits += 1
            j.add_done_callback(lambda j, x=x, g=g: self._fini(j, x, g))

    def _refaire(self, g):
        if g == self.gen and not self.ferme:
            self.ex, self.faits = self._neuf(), 0; self.gen += 1   # l'ancien se nettoie seul ; l'arreter ici bloquerait (Python 3.12)
            print("Un calculateur s'est arrêté, je le relance.", flush=True)

    def _fini(self, j, x, g):
        rang, no, F, f, a, essais = x; e = j.exception() if not j.cancelled() else BrokenProcessPool("arrêté")
        with self.v:
            self.actifs -= 1
            if isinstance(e, BrokenProcessPool) and not self.ferme:
                self._refaire(g)
                if essais < 2: heapq.heappush(self.file, (rang, no, F, f, a, essais + 1)); F = None
                else: e = RuntimeError("Le calcul s'est arrêté, sans doute par manque de mémoire. Ferme d'autres apps et réessaie.")
        if F is not None:
            if e: F.set_exception(e)
            else: F.set_result(j.result())
        self._suite()

    @property
    def _processes(self): return dict(getattr(self.ex, "_processes", None) or {})

    def shutdown(self, wait=False, cancel_futures=True):
        with self.v: self.ferme = True; L, self.file = self.file, []
        for x in L:
            if x[2].running(): x[2].set_exception(RuntimeError("L'app se ferme."))
            else: x[2].cancel()
        self.ex.shutdown(wait=wait, cancel_futures=True)
