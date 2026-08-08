from flask import Flask, render_template

app = Flask(__name__)


@app.route("/")
def home():
    return render_template("main.html")


@app.route("/login/")
def login_route():
    return render_template("login/main.html")

app.run(debug=True)