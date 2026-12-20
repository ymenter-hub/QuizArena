from django.conf import settings
from django.db import models


class ImportSource(models.TextChoices):
    FILE_CSV = "FILE_CSV", "CSV file"
    FILE_JSON = "FILE_JSON", "JSON file"
    OPENTDB = "OPENTDB", "Open Trivia DB"


class ImportReport(models.Model):
    quiz = models.ForeignKey(
        "quizzes.Quiz", on_delete=models.CASCADE, related_name="import_reports"
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="import_reports"
    )
    source = models.CharField(max_length=9, choices=ImportSource.choices)
    filename = models.CharField(max_length=255, blank=True)
    total_rows = models.PositiveIntegerField(default=0)
    imported = models.PositiveIntegerField(default=0)
    rejected = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["quiz", "created_at"], name="imp_report_quiz_created_idx")]


class ImportRowError(models.Model):
    report = models.ForeignKey(ImportReport, on_delete=models.CASCADE, related_name="row_errors")
    row = models.PositiveIntegerField()
    code = models.CharField(max_length=50)
    message = models.CharField(max_length=255)
    raw = models.JSONField(default=dict)
