# Third-party notices

The MIT license at the package root covers the Manager's original code and documentation. The following bundled components retain their own licenses and copyright notices. Preserve those files when redistributing.

- **Python 3.12** and its bundled libraries: `app/python/LICENSE.txt` and notices within the runtime. The runtime is included only in the portable Windows package.
- **Tcl/Tk**: license notices in `app/python/tcl/` (including `license.terms`).
- **hidapi / cython-hidapi 0.15.0**: `app/runtime/vendor/hidapi-0.15.0.dist-info/licenses/`. The bundled distribution provides BSD/GPL alternatives and the upstream HIDAPI notices; retain all supplied notices. The Windows wheel is included in the portable package, not the public source tree.
- **Noto Sans JP** and **Pretendard**: bundled font license notices in `app/fonts/` (SIL Open Font License).
- **Microsoft Visual C++ runtime components**: included with the portable Python runtime; these remain subject to their upstream redistribution terms.

Windows fonts such as Verdana and Consolas are referenced from the operating system and are not bundled.

OutFox, ITGMania, StepMania, PayPal, GitHub, SkillAttack, Zenius -I- vanisher, and other referenced services and products belong to their respective owners. This project is not affiliated with or endorsed by them. Downloaded game assets remain subject to their owners' terms and are not licensed by this project.

- **libsndfile (libsndfile-1.2.2)**: used through its dynamic C API to render standalone preview WAVs. The Windows DLL is supplied by the soundfile 0.13.1 Windows wheel. Upstream-provided licenses and the verified wheel URL/hash are retained in `app/runtime/random-audio/decoder/`. libsndfile is LGPL-2.1-or-later; source: https://github.com/libsndfile/libsndfile . No system installation is required.
