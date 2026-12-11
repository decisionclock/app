# Third-party notices

Decision Clock itself is under the MIT licence (see `LICENSE`). It builds on the following work by others.

| Component | Where it is used | Licence | Source |
|---|---|---|---|
| SCO community setup example | `compose.yaml` and `webgateway/` are derived from it | MIT; the copyright notice is in the upstream `LICENSE` file | https://github.com/intersystems-community/sco-community-setup-example |
| CrunchCo contest dataset | Downloaded by `scripts/fetch-data.sh` at a pinned commit into `data/contest/`; not stored in this repository | MIT, InterSystems | See the URL and commit in `scripts/fetch-data.sh` |
| InterSystems Supply Chain Orchestrator Community Edition | Container image `intersystems/supplychainorchestrator-community:2026.1-1.7.3`, pulled at `make up`; not redistributed | InterSystems Community Edition terms | https://containers.intersystems.com |
| InterSystems Web Gateway | Container image named in `compose.yaml`, pulled at `make up`; not redistributed | InterSystems terms | https://containers.intersystems.com |
| Python 3.12 Alpine image | Runs the weather mock; pulled at `make up` | PSF licence and the licences of the Alpine packages | https://hub.docker.com/_/python |

No third-party source code is copied into `src/`, `src-deferred/`, `python/`, `ui/`, `tools/` or `tests/`. The Python code uses the standard library only. The interface loads no fonts, scripts or styles from the network.

The synthetic zone humidity dataset in `data/synthetic/zone-humidity/` is original to this repository and under the same MIT licence.
