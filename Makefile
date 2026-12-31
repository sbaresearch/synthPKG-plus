.PHONY: reproduce
reproduce:  ## re-compute every paper number offline after the pinned downloads ($0, about 50 min); needs `make data` first
	bash scripts/reproduce/all.sh

.PHONY: data
data:  ## download PKG-100 and PKG-6x4 into data/ (SHA-256 checked)
	bash scripts/reproduce/download_data.sh

.PHONY: ontology-checks
ontology-checks:  ## ROBOT + HermiT consistency and OWL 2 DL profile check (Docker), report in out/ontology-checks/
	bash scripts/run_ontology_checks_docker.sh
