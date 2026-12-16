import contextvars

trace_id = contextvars.ContextVar("trace_id", default=None)
span_id = contextvars.ContextVar("span_id", default=None)
parent_span_id = contextvars.ContextVar("parent_span_id", default=None)
