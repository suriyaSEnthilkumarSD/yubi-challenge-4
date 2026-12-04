IMAGE_NAME := yubi-voice-auditor

.PHONY: run local

run:
	docker build -t $(IMAGE_NAME) .
	docker run --rm $(IMAGE_NAME)

local:
	pytest -q && python -m src.main