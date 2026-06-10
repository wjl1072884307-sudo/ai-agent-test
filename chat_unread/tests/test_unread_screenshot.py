import numpy as np

from src.models.contracts import TextBlock
from src.orchestrator.unread_screenshot import UnreadScreenshotAnalyzer


class FakeOCR:
    def read(self, _image):
        return [
            TextBlock(text="杨莹自拍馆前台日结300-500+包吃住", bbox=(140, 190, 280, 24), confidence=0.99),
            TextBlock(text="14:38", bbox=(520, 192, 50, 20), confidence=0.99),
            TextBlock(text="女生比较喜欢的那种", bbox=(140, 225, 150, 20), confidence=0.99),
            TextBlock(text="吴女士自拍馆前台日结300-500+包吃住", bbox=(140, 290, 280, 24), confidence=0.99),
            TextBlock(text="14:11", bbox=(520, 292, 50, 20), confidence=0.99),
            TextBlock(text="地址在哪", bbox=(140, 325, 80, 20), confidence=0.99),
        ]


def test_analyzer_extracts_total_contacts_counts_and_messages() -> None:
    import cv2

    image = np.full((520, 1400, 3), 255, dtype=np.uint8)
    cv2.rectangle(image, (50, 100), (92, 122), (0, 0, 255), thickness=-1)
    cv2.circle(image, (210, 220), 10, (0, 0, 255), thickness=-1)
    cv2.circle(image, (210, 320), 10, (0, 0, 255), thickness=-1)
    badge_values = iter([204, 3, 1])

    analyzer = UnreadScreenshotAnalyzer(FakeOCR(), badge_reader=lambda _crop: next(badge_values))

    analysis = analyzer.analyze(image)

    assert analysis.app_unread_count == 204
    assert [row.contact for row in analysis.rows] == ["杨莹", "吴女士"]
    assert [row.unread_count for row in analysis.rows] == [3, 1]
    assert [row.message for row in analysis.rows] == ["女生比较喜欢的那种", "地址在哪"]
