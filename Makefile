DC = scripts/compose
export PYTHONDONTWRITEBYTECODE = 1

.PHONY: setup up down restart status doctor logs cli test test-integration test-call test-load backup restore upgrade
setup:
	./setup.sh
up:
	./setup.sh --check
	scripts/certificates
	$(DC) up -d --wait --build
down:
	$(DC) down
restart:
	$(DC) restart
status:
	$(DC) ps
doctor:
	scripts/doctor
logs:
	$(DC) logs -f --tail=100
cli:
	$(DC) exec asterisk asterisk -rvvv
test:
	uv run --frozen python -m pytest -m 'not integration'
test-integration test-call test-load:
	scripts/test $(@:test-%=%)
backup:
	scripts/database backup
restore:
	scripts/database restore
upgrade: backup
	$(DC) pull --ignore-buildable
	$(DC) build --pull
	$(MAKE) up
	scripts/doctor
