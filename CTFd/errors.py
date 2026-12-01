import jinja2.exceptions
from flask import render_template
from werkzeug.exceptions import InternalServerError

from CTFd.models import db


def render_error(error):
    db.session.rollback()
    if (
        isinstance(error, InternalServerError)
        and error.description == InternalServerError.description
    ):
        error.description = "An Internal Server Error has occurred"
    try:
        return (
            render_template(
                "errors/{}.html".format(error.code),
                error=error.description,
            ),
            error.code,
        )
    except jinja2.exceptions.TemplateNotFound:
        return error.get_response()
