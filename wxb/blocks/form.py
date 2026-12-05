"""The `form` block (plan 10.7) -- and the honest limits of a static target.

A form is a <form> element and nothing else until something RECEIVES it. This
builder has no server of its own, so there are exactly three ways a submission
can reach a human, and the block renders each one:

  netlify   `data-netlify="true"` + a hidden form-name. Netlify does the
            server side; it is the best static answer IF the site is deployed
            there, and does nothing anywhere else.
  endpoint  `action=<url>` to a third-party form service (Formspree,
            Formsubmit.co, Basin, Getform -- all have free tiers).
  mailto    `action="mailto:<addr>"` with `enctype="text/plain"`. Works
            everywhere, loses half the submitters (it opens their mail client)
            and looks amateur. It is the fallback, and the help text says so.

Spam: reCAPTCHA/hCaptcha need a SERVER to verify the token against, so they
cannot work here. Netlify's built-in filtering can. What this block ships is a
honeypot -- a field hidden from humans that only bots fill in -- which cuts the
noise but is not a security control, and the rendered comment says exactly
that rather than overselling it.
"""

from html import escape as html_escape

from .. import const
from .. import text as T
from ..registry import register, BlockSpec, FieldSpec
from ..render.blocks import props_of

_md, esc = T._md, T.esc

MODES = const.FORM_MODES
METHODS = const.FORM_METHODS

# The input types a form field may be. Kept to what a plain <form> can do
# without any JS: everything else would need a server or a library.
INPUT_TYPES = (("text", "Text"), ("email", "Email"), ("tel", "Phone"),
               ("number", "Number"), ("date", "Date"), ("textarea", "Paragraph"),
               ("select", "Dropdown"), ("checkbox", "Checkbox"))
_INPUT_TYPE_KEYS = tuple(k for k, _ in INPUT_TYPES)

_MODE_HELP = {
    "netlify": "Netlify does the server side: submissions land in the Netlify "
               "form inbox. Only works when the site is deployed on Netlify.",
    "endpoint": "Submissions are sent to a third-party form service; this "
                "builder has no server of its own. Formspree, Formsubmit.co, "
                "Basin and Getform all have free tiers.",
    "mailto": "Opens the visitor's mail client -- it loses about half of "
              "submitters and looks amateur. The fallback, not the plan.",
}

# The whole delivery question in one string, for the mode field itself: the
# plan's "impossible on a plain static host" note belongs in the UI copy, and
# this is where the UI reads it from.
_MODE_HELP_ALL = (
    "Netlify: Netlify does the server side (deployed on Netlify only). "
    "Endpoint: " + _MODE_HELP["endpoint"] + " Mailto: " + _MODE_HELP["mailto"])

_SPAM_COMMENT = ("<!-- Honeypot: a field humans never see, which only bots fill "
                 "in. It cuts the noise, but server-verified spam protection "
                 "(reCAPTCHA, hCaptcha) needs a server to check the token "
                 "against, and a static site has none. Netlify's built-in "
                 "filtering is the real answer if you deploy there. -->")


def _field_rows(p):
    """props["fields"] read leniently: a list of {key,label,type,required,
    options}. Malformed rows are skipped, a malformed list yields nothing."""
    rows = p.get("fields")
    if not isinstance(rows, list):
        return []
    out = []
    for r in rows:
        if not isinstance(r, dict):
            continue
        key = str(r.get("key") or "")
        if not const.FIELD_KEY_RE.match(key):
            continue
        out.append(r)
    return out


def _input_html(row):
    """One labelled control. Every string goes through esc(); the name/value
    attributes are escaped too, so a hostile field key cannot break out."""
    key = str(row.get("key"))
    label = str(row.get("label") or key)
    ftype = row.get("type") or "text"
    if ftype not in _INPUT_TYPE_KEYS:
        ftype = "text"
    req = " required" if row.get("required") else ""
    name = ' name="%s"' % html_escape(key, quote=True)
    out = ['<p class="wb-form-field"><label class="wb-form-label">%s' % esc(label)]
    if ftype == "textarea":
        out.append('<textarea class="wb-form-input wb-form-textarea"%s%s rows="5"></textarea>'
                   % (name, req))
    elif ftype == "select":
        opts = row.get("options")
        opts = opts if isinstance(opts, list) else []
        cells = "".join('<option value="%s">%s</option>'
                        % (html_escape(str(o), quote=True), esc(o)) for o in opts)
        out.append('<select class="wb-form-input"%s%s>%s</select>' % (name, req, cells))
    elif ftype == "checkbox":
        out.append('<label class="wb-form-check"><input type="checkbox"%s%s>%s</label>'
                   % (name, req, esc(label)))
        out.append("</p>")
        return "".join(out)
    else:
        out.append('<input class="wb-form-input" type="%s"%s%s>' % (ftype, name, req))
    out.append("</label></p>")
    return "".join(out)


def r_form(node, ctx):
    """A static <form>. See the module docstring for what each mode can and
    cannot do -- the block never pretends to deliver anything itself."""
    p = props_of(node)
    mode = p.get("mode") if p.get("mode") in MODES else "netlify"
    endpoint = str(p.get("endpoint") or "").strip()
    method = p.get("method") if p.get("method") in METHODS else "post"
    submit = str(p.get("submit_label") or "Send")
    rows = _field_rows(p)

    attrs = ['class="wb-form"']
    hidden = []
    if mode == "netlify":
        # Netlify keys submissions off data-netlify + a hidden form-name
        attrs.extend(['method="post"', 'data-netlify="true"',
                      'data-netlify-honeypot="_gotcha"'])
        form_name = str(p.get("form_name") or "contact")
        attrs.append('name="%s"' % html_escape(form_name, quote=True))
        hidden.append('<input type="hidden" name="form-name" value="%s">'
                      % html_escape(form_name, quote=True))
    elif mode == "endpoint":
        href = T.safe_url(endpoint)
        if href is None:
            return T.chip("form: the endpoint mode needs an http(s) URL")
        attrs.extend(['method="%s"' % method,
                      'action="%s"' % html_escape(href, quote=True)])
    else:  # mailto
        if not endpoint:
            return T.chip("form: the mailto mode needs an email address")
        # text/plain is the only enctype a mailto: handler can actually read
        attrs.extend(['method="post"', 'enctype="text/plain"',
                      'action="mailto:%s"' % html_escape(endpoint, quote=True)])

    out = ["<form %s>" % " ".join(attrs)]
    out.extend(hidden)
    if not rows:
        out.append(T.chip("form has no fields"))
    out.extend(_input_html(r) for r in rows)
    out.append(_SPAM_COMMENT)
    # the honeypot: display:none keeps humans out, tabindex/-1 and autocomplete
    # keep it out of the keyboard and password-manager path too
    out.append('<input type="text" name="_gotcha" value="" tabindex="-1" '
               'autocomplete="off" style="display:none" aria-hidden="true">')
    out.append('<p><button class="btn pill wb-form-submit" type="submit">%s</button></p>'
               % esc(submit))
    out.append("</form>")
    return "".join(out)


register(BlockSpec(type="form", label="Form", icon="contact", group="Contact & Forms",
                   order=20,
                   blurb="A contact form delivered by Netlify, a form service, or mailto",
                   render=r_form,
                   fields=(
                       FieldSpec("fields", "objects", "Fields",
                                 default=[{"key": "name", "label": "Name", "type": "text",
                                           "required": True, "options": []},
                                          {"key": "email", "label": "Email", "type": "email",
                                           "required": True, "options": []},
                                          {"key": "message", "label": "Message",
                                           "type": "textarea", "required": True,
                                           "options": []}],
                                 required=True, group="Content",
                                 fields=(
                                     FieldSpec("key", "slug", "Field name",
                                               help="Used as the input's name attribute",
                                               required=True),
                                     FieldSpec("label", "text", "Label", required=True),
                                     FieldSpec("type", "enum", "Input type",
                                               default="text", options=INPUT_TYPES),
                                     FieldSpec("required", "bool", "Required",
                                               default=False),
                                     FieldSpec("options", "strings", "Options",
                                               help="Dropdown choices only"))),
                       FieldSpec("mode", "enum", "Delivery", default="netlify",
                                 required=True, group="Delivery",
                                 help=_MODE_HELP_ALL, options=(
                                     ("netlify", "Netlify forms"),
                                     ("endpoint", "A form service URL"),
                                     ("mailto", "Email (mailto)"))),
                       FieldSpec("endpoint", "url", "Endpoint", default="",
                                 group="Delivery",
                                 help="The form service URL, or the email address "
                                      "for mailto. Required except on Netlify."),
                       FieldSpec("method", "enum", "Method", default="post",
                                 group="Delivery", options=(("post", "POST"), ("get", "GET")),
                                 show_if=(("mode", "endpoint"),)),
                       FieldSpec("form_name", "slug", "Form name", default="contact",
                                 group="Delivery",
                                 help="Netlify only: the name submissions are filed under",
                                 show_if=(("mode", "netlify"),)),
                       FieldSpec("submit_label", "text", "Button label", default="Send",
                                 group="Content"),
                       FieldSpec("success_message", "textarea", "Success message",
                                 default="Thanks — your message is on its way.",
                                 group="Content",
                                 help="Shown by the receiving service's thank-you "
                                      "page; this builder has no server to show it "
                                      "on its own."),
                   )))