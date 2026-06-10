def test_import_src() -> None:
    import src

    assert src is not None


def test_import_tdd_packages() -> None:
    import src.ai
    import src.ai.client
    import src.ai.extractor
    import src.ai.summarizer
    import src.config
    import src.models
    import src.observability
    import src.ocr
    import src.ocr.reader
    import src.orchestrator
    import src.orchestrator.image_import
    import src.orchestrator.unread_screenshot
    import src.storage
    import src.web
    import src.web.app
