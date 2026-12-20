DC = scripts/compose
export PYTHONDONTWRITEBYTECODE = 1

.PHONY: setup up down restart status doctor logs cli test test-integration test-call test-load backup restore upgrade
setup:
	./setup.sh
up:
	./setup.sh --check
	scripts/certificates
	$(DC) up -d --wait $(if $(wildcard .env.d/images.env),--no-build,--build)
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
ifneq ($(wildcard .env.d/images.env),)
	scripts/prebuilt
else
	$(DC) pull --ignore-buildable
	$(DC) build --pull
endif
	$(MAKE) up
	scripts/doctor
