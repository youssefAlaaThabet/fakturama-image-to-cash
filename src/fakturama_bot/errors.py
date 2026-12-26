class ManualReview(Exception):
    """The run must stop and a person must decide.

    Raised whenever continuing would mean guessing: ambiguous master data, a
    value that will not verify, or a control that cannot be identified.
    """


class ControlNotFound(ManualReview):
    """A UI control could not be located by any grounding strategy."""
