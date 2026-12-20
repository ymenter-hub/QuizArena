import pytest
from django.contrib.auth import get_user_model

from apps.imports.models import ImportReport, ImportRowError, ImportSource
from apps.quizzes.models import Quiz

User = get_user_model()


@pytest.fixture
def report(db):
    teacher = User.objects.create(username="teacher", role="TEACHER")
    quiz = Quiz.objects.create(
        owner=teacher,
        title="Web basics",
        duration_seconds=600,
        points_correct="2.00",
        points_wrong="-0.50",
    )
    return ImportReport.objects.create(
        quiz=quiz, created_by=teacher, source=ImportSource.FILE_CSV, filename="q.csv"
    )


def test_a_new_report_starts_with_zero_counts(report):
    assert (report.total_rows, report.imported, report.rejected) == (0, 0, 0)
    assert report.created_at is not None


def test_a_rejected_row_keeps_the_raw_data_as_json(report):
    raw = {"question": "", "option_a": "yes", "correct": "A"}
    ImportRowError.objects.create(
        report=report, row=6, code="missing_question", message="Question text is empty.", raw=raw
    )
    assert report.row_errors.get().raw == raw


def test_deleting_a_report_deletes_its_row_errors(report):
    ImportRowError.objects.create(report=report, row=2, code="x", message="m", raw={})
    report.delete()
    assert not ImportRowError.objects.exists()
