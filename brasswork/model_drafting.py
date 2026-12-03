"""Draft with the model, and fall back to the offline drafter when it cannot be done."""

from dataclasses import replace

from brasswork.areas import AreasFile
from brasswork.drafting import BY_CODE_AFTER_FAILURE, Draft, offline_draft
from brasswork.guard import guarded_draft
from brasswork.ingest import Submission
from brasswork.model_client import ModelFailed, Settings, ask_model
from brasswork.model_input import build_input
from brasswork.rules import RuleCheck
from brasswork.screening import screen

GIVE_UP_AFTER = 3  # applications in a row for which the endpoint itself failed


class ModelDrafter:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.endpoint_failures_in_a_row = 0
        self.last_failure = ""  # why the latest model call failed, if any did

    def draft(self, submission: Submission, areas_file: AreasFile, checks: list[RuleCheck],
              earlier_time_unusable: bool) -> Draft:
        if self.endpoint_failures_in_a_row >= GIVE_UP_AFTER:
            why = "the model was not asked, because the endpoint kept failing"
        else:
            screening = screen(submission)
            sent = build_input(submission, areas_file, screening)
            try:
                reply = ask_model(self.settings, sent.messages)
            except ModelFailed as failure:
                why = str(failure)
                self.last_failure = why
                in_a_row = self.endpoint_failures_in_a_row + 1
                self.endpoint_failures_in_a_row = in_a_row if failure.endpoint_failed else 0
            else:
                self.endpoint_failures_in_a_row = 0
                draft = guarded_draft(reply, sent, submission, areas_file, checks, screening,
                                      earlier_time_unusable)
                return replace(draft, model=self.settings.model)

        draft = offline_draft(submission, areas_file, checks, earlier_time_unusable)
        reasons = draft.review_reasons + [f"Drafted without the model: {why}."]
        return replace(draft, needs_review=True, review_reasons=reasons, drafted_by=BY_CODE_AFTER_FAILURE)
