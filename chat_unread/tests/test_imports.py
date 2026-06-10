def test_import_src() -> None:
    import src

    assert src is not None


def test_import_tdd_packages() -> None:
    import src.ai
    import src.ai.client
    import src.ai.extractor
    import src.ai.summarizer
    import src.automation
    import src.automation.actions
    import src.capture
    import src.capture.screenshot
    import src.capture.window
    import src.config
    import src.detector
    import src.detector.badge_count
    import src.detector.unread
    import src.models
    import src.observability
    import src.ocr
    import src.ocr.reader
    import src.orchestrator
    import src.orchestrator.runner
    import src.storage
    import src.web
    import src.web.app
