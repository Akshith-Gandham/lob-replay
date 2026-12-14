# Sanitizer build of the engine

`scripts/sanitize_wsl.sh` builds `lobsim.engine._book` from `git archive HEAD` of `lob-simulator` (commit 8593966) in WSL Ubuntu 24.04 with GCC 13.3, `-fsanitize=address,undefined -fno-sanitize-recover=undefined -O1 -g`, preloads the ASan and UBSan runtimes into CPython 3.12, and runs:

1. the 71 engine tests (basic, depth/queue, differential, events, invariants, matching, modify, orders, STP, golden fixture, including the Hypothesis ones);
2. 4 STP modes x 150,000 random operations (GTC, IOC, FOK, post-only, market, cancel, modify_reduce, traders 0 to 3) compared against `reference.py` every 5,000 steps.

Result (`results/sanitizers.txt`): all pass, no ASan or UBSan report. A deliberate heap overflow through `ctypes` is reported by ASan in the same environment, and `_book.so` contains 26 ASan and 13 UBSan symbols, so the instrumentation was active.

What this does and does not show:
- It shows no memory error or undefined behaviour was triggered by those inputs. It does not show their absence.
- Leak detection is off (`detect_leaks=0`): CPython itself reports many allocations at exit that are not engine bugs. The engine's memory use is not audited.
- The Cython directives `boundscheck=False` and `wraparound=False` mean the compiled code relies on indices being valid; ASan covers heap overflows, not every logic error that would be an `IndexError` in the reference.
- The real exchange replay (25M messages) was not run under the sanitizers, only the tests and the random stream above. No claim in the README depends on this.
