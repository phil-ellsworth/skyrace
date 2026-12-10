PY ?= python3

.PHONY: demo test demo-media

demo:            ## replay the bundled sample race on http://127.0.0.1:8805
	$(PY) -m skyrace demo

test:            ## run the test suite (stdlib only)
	$(PY) -m unittest -q

demo-media:      ## re-render docs/img (needs ffmpeg + uv)
	uv run --no-project --with playwright python scripts/render_demo.py
