from flask import Blueprint, abort, make_response, render_template
from jinja2 import TemplateNotFound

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
        response = make_response(render_template("kn1ghts/shell.html"))
    except TemplateNotFound as error:
        if error.name == "kn1ghts/shell.html":
            abort(404)
        raise
    response.cache_control.no_store = True
    return response
