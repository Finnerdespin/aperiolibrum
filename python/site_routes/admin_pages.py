"""Beheerpagina's van het portaal (alleen super_owner).

De pagina's staan onder `/admin/` zodat ze niet botsen met de bestaande
hoofdbapp-routes (`/home/` is het dashboard, `/users/` zijn de leden).
"""
from flask import render_template

from python.utils import admin_required
from ._shared import non_api_routes


@non_api_routes.route("/admin/")
@admin_required
def admin_overview():
    return render_template("admin/overview.html", active="admin_overview")


@non_api_routes.route("/admin/libraries/")
@admin_required
def libraries_page():
    return render_template("admin/libraries.html", active="admin_libraries")


@non_api_routes.route("/admin/libraries/new/")
@admin_required
def library_new_page():
    return render_template("admin/library_new.html", active="admin_libraries")


@non_api_routes.route("/admin/subscriptions/")
@admin_required
def subscriptions_page():
    return render_template("admin/subscriptions.html", active="admin_subscriptions")


@non_api_routes.route("/admin/users/")
@admin_required
def users_page():
    return render_template("admin/users.html", active="admin_users")


@non_api_routes.route("/admin/demo-books/")
@admin_required
def demo_books_page():
    return render_template("admin/demo_books.html", active="admin_demo_books")


@non_api_routes.route("/admin/verify-links/")
@admin_required
def verify_links_page():
    return render_template("admin/verify_links.html", active="admin_verify_links")


@non_api_routes.route("/admin/bug-labels/")
@admin_required
def bug_labels_page():
    return render_template("admin/bug_labels.html", active="admin_bug_labels")


@non_api_routes.route("/admin/moderation/")
@admin_required
def moderation_page():
    return render_template("admin/moderation.html", active="admin_moderation")


@non_api_routes.route("/admin/audit/")
@admin_required
def audit_page():
    return render_template("admin/audit.html", active="admin_audit")


@non_api_routes.route("/admin/email-tracking/")
@admin_required
def email_tracking_page():
    return render_template("admin/email_tracking.html", active="admin_email_tracking")


@non_api_routes.route("/admin/mail/")
@admin_required
def mail_compose_page():
    return render_template("admin/mail_compose.html", active="admin_mail")
