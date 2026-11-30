from flask import Blueprint, abort, make_response, render_template
from jinja2 import TemplateNotFound

from CTFd.utils.user import get_current_user

shell = Blueprint(
    "kn1ghts",
    __name__,
    url_prefix="/kn1ghts",
    template_folder="templates",
    static_folder="static",
)


@shell.get("/")
def index():
    try:
        user = get_current_user()
        response = make_response(
            render_template(
                "kn1ghts/shell.html",
                kn1ghts_onboarding=user is not None and user.type != "admin",
            )
        )
    except TemplateNotFound as error:
        if error.name == "kn1ghts/shell.html":
            abort(404)
        raise
    response.cache_control.no_store = True
    return response
