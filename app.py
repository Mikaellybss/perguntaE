import os
import re
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import quote_plus

from dotenv import load_dotenv
from flask import (
    Flask, render_template, redirect, url_for, flash, request, abort,
    send_from_directory
)
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from flask_login import (
    LoginManager, UserMixin, login_user, login_required,
    logout_user, current_user
)
from sqlalchemy import func
from werkzeug.security import generate_password_hash, check_password_hash

basedir = os.path.abspath(os.path.dirname(__file__))
DB_PATH = os.path.join(basedir, "duvidas.db")

load_dotenv(os.path.join(basedir, ".env"))
CURRENT_DATABASE = os.getenv("CURRENT_DATABASE", "sqlite")

app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "troque-esta-chave-em-producao")

# ----------------------- BANCO DE DADOS -----------------------
if CURRENT_DATABASE == "postgresql":
    app.config["SQLALCHEMY_DATABASE_URI"] = (
        f"postgresql+psycopg2://{os.getenv('DB_USERNAME')}:{quote_plus(os.getenv('DB_PASSWORD', ''))}"
        f"@{os.getenv('DB_HOST')}:{os.getenv('DB_PORT')}/{os.getenv('DB_NAME')}?sslmode=require"
    )
    app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
        "pool_pre_ping": True,
        "connect_args": {"connect_timeout": 10},  # dá erro em 10s se a rede bloquear
    }
elif CURRENT_DATABASE == "mysql":
    app.config["SQLALCHEMY_DATABASE_URI"] = (
        f"mysql+mysqlconnector://{os.getenv('DB_USERNAME')}:{quote_plus(os.getenv('DB_PASSWORD', ''))}"
        f"@{os.getenv('DB_HOST')}:{os.getenv('DB_PORT')}/{os.getenv('DB_NAME')}"
    )
    app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {"pool_pre_ping": True}
else:
    app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///" + DB_PATH

app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

# ----------------------- ANEXOS -----------------------
UPLOAD_DIR = "/tmp/uploads" if os.getenv("VERCEL") else os.path.join(basedir, "uploads")  # fora de /static: o acesso é controlado pela rota
os.makedirs(UPLOAD_DIR, exist_ok=True)
app.config["MAX_CONTENT_LENGTH"] = 60 * 1024 * 1024  # limite total por envio

EXT_IMAGENS = {"png", "jpg", "jpeg", "gif", "webp"}
EXT_PERMITIDAS = EXT_IMAGENS | {"pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "txt", "zip"}
MAX_ANEXOS = 5
MAX_BYTES_ANEXO = 10 * 1024 * 1024

# ----------------------- FUSO HORÁRIO (BRASÍLIA) -----------------------
try:
    from zoneinfo import ZoneInfo
    FUSO_BRASILIA = ZoneInfo("America/Sao_Paulo")
except Exception:  # sem tzdata instalado: o Brasil não tem horário de verão desde 2019
    FUSO_BRASILIA = timezone(timedelta(hours=-3))


def agora_brasilia():
    """Data e hora atuais de Brasília (sem tzinfo, para guardar no banco)."""
    return datetime.now(FUSO_BRASILIA).replace(tzinfo=None)


db = SQLAlchemy(app)
migrate = Migrate(app, db)

login_manager = LoginManager(app)
login_manager.login_view = "login"
login_manager.login_message = "Faça login para continuar."
login_manager.login_message_category = "aviso"


# ----------------------- MODELOS -----------------------

# Vínculo N:N entre professores e matérias
usuario_materia = db.Table(
    "usuario_materia",
    db.Column("usuario_id", db.Integer, db.ForeignKey("usuario.id"), primary_key=True),
    db.Column("materia_id", db.Integer, db.ForeignKey("materia.id"), primary_key=True),
)


class Materia(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(80), unique=True, nullable=False)

    professores = db.relationship("Usuario", secondary=usuario_materia,
                                  back_populates="materias")


class Usuario(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False)
    senha_hash = db.Column(db.String(255), nullable=False)
    papel = db.Column(db.String(20), nullable=False)  # 'aluno' ou 'professor'

    # matérias pelas quais o professor é responsável
    materias = db.relationship("Materia", secondary=usuario_materia,
                               back_populates="professores")

    duvidas = db.relationship("Duvida", backref="autor", lazy=True,
                              foreign_keys="Duvida.autor_id")
    respostas = db.relationship("Resposta", backref="autor", lazy=True,
                                foreign_keys="Resposta.autor_id")

    def set_senha(self, senha):
        self.senha_hash = generate_password_hash(senha)

    def checar_senha(self, senha):
        return check_password_hash(self.senha_hash, senha)

    @property
    def is_professor(self):
        return self.papel == "professor"

    @property
    def materias_texto(self):
        return ", ".join(sorted(m.nome for m in self.materias))


class Duvida(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    titulo = db.Column(db.String(150), nullable=False)
    corpo = db.Column(db.Text, nullable=False)
    criada_em = db.Column(db.DateTime, default=agora_brasilia)
    autor_id = db.Column(db.Integer, db.ForeignKey("usuario.id"), nullable=False)
    materia_id = db.Column(db.Integer, db.ForeignKey("materia.id"), nullable=False)

    materia = db.relationship("Materia")
    respostas = db.relationship(
        "Resposta", backref="duvida", lazy=True,
        cascade="all, delete-orphan",
        order_by="Resposta.criada_em"
    )
    anexos = db.relationship("Anexo", backref="duvida", lazy=True,
                             cascade="all, delete-orphan",
                             foreign_keys="Anexo.duvida_id")

    @property
    def respondida(self):
        # respondida = já recebeu resposta de ao menos um professor
        return any(r.autor.is_professor for r in self.respostas)


class Resposta(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    corpo = db.Column(db.Text, nullable=False)
    criada_em = db.Column(db.DateTime, default=agora_brasilia)
    autor_id = db.Column(db.Integer, db.ForeignKey("usuario.id"), nullable=False)
    duvida_id = db.Column(db.Integer, db.ForeignKey("duvida.id"), nullable=False)

    anexos = db.relationship("Anexo", backref="resposta", lazy=True,
                             cascade="all, delete-orphan",
                             foreign_keys="Anexo.resposta_id")


class Anexo(db.Model):
    """Arquivo ou foto anexado a uma dúvida OU a uma resposta."""
    id = db.Column(db.Integer, primary_key=True)
    nome_original = db.Column(db.String(150), nullable=False)
    nome_arquivo = db.Column(db.String(80), nullable=False)  # nome gerado (uuid) no disco
    tamanho = db.Column(db.Integer, nullable=False, default=0)
    criado_em = db.Column(db.DateTime, default=agora_brasilia)
    duvida_id = db.Column(db.Integer, db.ForeignKey("duvida.id"))
    resposta_id = db.Column(db.Integer, db.ForeignKey("resposta.id"))

    @property
    def extensao(self):
        return self.nome_arquivo.rsplit(".", 1)[-1].lower()

    @property
    def eh_imagem(self):
        return self.extensao in EXT_IMAGENS

    @property
    def tamanho_legivel(self):
        if self.tamanho < 1024 * 1024:
            return f"{max(1, round(self.tamanho / 1024))} KB"
        return f"{self.tamanho / (1024 * 1024):.1f} MB".replace(".", ",")

    @property
    def duvida_pai(self):
        return self.duvida if self.duvida_id else self.resposta.duvida


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(Usuario, int(user_id))


# ----------------------- FUNÇÕES AUXILIARES -----------------------

def normalizar_materia(texto):
    return re.sub(r"\s+", " ", texto).strip()[:80]


def resolver_materias(form):
    """Lê o formulário (checkboxes 'materias' + campo 'novas_materias') e devolve
    a lista de Materia escolhida, criando as novas que ainda não existem."""
    ids = [int(i) for i in form.getlist("materias") if i.isdigit()]
    escolhidas = Materia.query.filter(Materia.id.in_(ids)).all() if ids else []

    for bruta in form.get("novas_materias", "").split(","):
        nome_materia = normalizar_materia(bruta)
        if not nome_materia:
            continue
        existente = Materia.query.filter(
            func.lower(Materia.nome) == nome_materia.lower()).first()
        if existente is None:
            existente = Materia(nome=nome_materia)
            db.session.add(existente)
        if existente not in escolhidas:
            escolhidas.append(existente)
    return escolhidas


def pode_acessar(duvida):
    """Aluno: só as próprias dúvidas. Professor: só as das suas matérias."""
    if current_user.is_professor:
        return duvida.materia in current_user.materias
    return duvida.autor_id == current_user.id


SENHA_ERRO = ("A senha precisa ter no mínimo 6 caracteres e pelo menos "
              "1 caractere especial (ex.: ! @ # $ %).")


def senha_valida(senha):
    return len(senha) >= 6 and re.search(r"[^\w\s]|_", senha) is not None


def _nome_e_ext(arquivo):
    nome = re.split(r"[\\/]", arquivo.filename)[-1][:150]
    ext = nome.rsplit(".", 1)[-1].lower() if "." in nome else ""
    return nome, ext


def validar_arquivos(lista):
    """Devolve (arquivos_validos, mensagem_de_erro)."""
    arquivos = [f for f in lista if f and f.filename]
    if len(arquivos) > MAX_ANEXOS:
        return None, f"Envie no máximo {MAX_ANEXOS} arquivos por vez."
    for f in arquivos:
        nome, ext = _nome_e_ext(f)
        if ext not in EXT_PERMITIDAS:
            return None, f"Tipo de arquivo não permitido: {nome}"
        f.stream.seek(0, os.SEEK_END)
        tamanho = f.stream.tell()
        f.stream.seek(0)
        if tamanho == 0:
            return None, f"O arquivo {nome} está vazio."
        if tamanho > MAX_BYTES_ANEXO:
            return None, f"O arquivo {nome} passa de 10 MB."
    return arquivos, None


def salvar_anexos(arquivos, duvida_id=None, resposta_id=None):
    for f in arquivos:
        nome, ext = _nome_e_ext(f)
        guardado = f"{uuid.uuid4().hex}.{ext}"
        caminho = os.path.join(UPLOAD_DIR, guardado)
        f.save(caminho)
        db.session.add(Anexo(nome_original=nome, nome_arquivo=guardado,
                             tamanho=os.path.getsize(caminho),
                             duvida_id=duvida_id, resposta_id=resposta_id))


def aplicar_filtro(duvidas, filtro):
    if filtro == "pendentes":
        return [d for d in duvidas if not d.respondida]
    if filtro == "respondidas":
        return [d for d in duvidas if d.respondida]
    return duvidas


# ----------------------- AUTENTICAÇÃO -----------------------

@app.route("/")
def index():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/registrar", methods=["GET", "POST"])
def registrar():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    materias = Materia.query.order_by(Materia.nome).all()

    if request.method == "POST":
        nome = request.form.get("nome", "").strip()
        email = request.form.get("email", "").strip().lower()
        senha = request.form.get("senha", "")
        papel = request.form.get("papel")

        def erro(msg):
            flash(msg, "erro")
            return render_template("registrar.html", materias=materias, form=request.form)

        if not nome or not email or not senha or papel not in ("aluno", "professor"):
            return erro("Preencha todos os campos corretamente.")

        if not senha_valida(senha):
            return erro(SENHA_ERRO)

        if Usuario.query.filter_by(email=email).first():
            return erro("Já existe uma conta com este e-mail.")

        escolhidas = []
        if papel == "professor":
            escolhidas = resolver_materias(request.form)
            if not escolhidas:
                db.session.rollback()
                return erro("Escolha ao menos uma matéria ou cadastre uma nova.")

        usuario = Usuario(nome=nome, email=email, papel=papel)
        usuario.set_senha(senha)
        if papel == "professor":
            usuario.materias = escolhidas
        db.session.add(usuario)
        db.session.commit()

        # Sem login automático: o usuário precisa entrar pela tela de login.
        flash("Conta criada com sucesso! Faça login para entrar.", "sucesso")
        return redirect(url_for("login"))

    return render_template("registrar.html", materias=materias, form=request.form)


@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        senha = request.form.get("senha", "")

        usuario = Usuario.query.filter_by(email=email).first()
        if usuario and usuario.checar_senha(senha):
            login_user(usuario)
            return redirect(url_for("dashboard"))

        flash("E-mail ou senha inválidos.", "erro")
        return redirect(url_for("login"))

    return render_template("login.html")


@app.route("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("login"))


# ----------------------- DASHBOARDS -----------------------

@app.route("/dashboard")
@login_required
def dashboard():
    if current_user.is_professor:
        return redirect(url_for("painel_professor"))
    return redirect(url_for("painel_aluno"))


@app.route("/aluno")
@login_required
def painel_aluno():
    if current_user.is_professor:
        abort(403)

    filtro = request.args.get("filtro", "todas")
    todas = (Duvida.query.filter_by(autor_id=current_user.id)
             .order_by(Duvida.criada_em.desc()).all())

    pendentes = sum(1 for d in todas if not d.respondida)

    return render_template("dashboard_aluno.html",
                           duvidas=aplicar_filtro(todas, filtro), filtro=filtro,
                           total=len(todas), pendentes=pendentes)


@app.route("/professor")
@login_required
def painel_professor():
    if not current_user.is_professor:
        abort(403)

    filtro = request.args.get("filtro", "pendentes")
    ids = [m.id for m in current_user.materias]

    # o professor só enxerga dúvidas das matérias pelas quais é responsável
    if ids:
        todas = (Duvida.query.filter(Duvida.materia_id.in_(ids))
                 .order_by(Duvida.criada_em.desc()).all())
    else:
        todas = []

    total_pendentes = sum(1 for d in todas if not d.respondida)

    return render_template("dashboard_professor.html",
                           duvidas=aplicar_filtro(todas, filtro), filtro=filtro,
                           total_pendentes=total_pendentes, total=len(todas))


@app.route("/professor/materias", methods=["GET", "POST"])
@login_required
def minhas_materias():
    """O professor vincula/desvincula matérias e cadastra novas quando quiser."""
    if not current_user.is_professor:
        abort(403)

    if request.method == "POST":
        escolhidas = resolver_materias(request.form)
        if not escolhidas:
            db.session.rollback()
            flash("Mantenha ao menos uma matéria vinculada ao seu perfil.", "erro")
        else:
            current_user.materias = escolhidas
            db.session.commit()
            flash("Suas matérias foram atualizadas.", "sucesso")
            return redirect(url_for("painel_professor"))

    materias = Materia.query.order_by(Materia.nome).all()
    vinculadas = {m.id for m in current_user.materias}
    return render_template("minhas_materias.html", materias=materias, vinculadas=vinculadas)


# ----------------------- DÚVIDAS -----------------------

@app.route("/duvida/nova", methods=["GET", "POST"])
@login_required
def nova_duvida():
    if current_user.is_professor:
        abort(403)

    # só matérias que possuem ao menos um professor responsável
    materias = [m for m in Materia.query.order_by(Materia.nome).all() if m.professores]

    if request.method == "POST":
        titulo = request.form.get("titulo", "").strip()
        corpo = request.form.get("corpo", "").strip()
        materia_id = request.form.get("materia_id", "")
        materia = next((m for m in materias if str(m.id) == materia_id), None)
        arquivos, erro_arquivo = validar_arquivos(request.files.getlist("anexos"))

        if materia is None:
            flash("Selecione uma matéria da lista.", "erro")
        elif not titulo or not corpo:
            flash("Preencha o título e a descrição da dúvida.", "erro")
        elif erro_arquivo:
            flash(erro_arquivo, "erro")
        else:
            duvida = Duvida(titulo=titulo, corpo=corpo, materia_id=materia.id,
                            autor_id=current_user.id)
            db.session.add(duvida)
            db.session.flush()  # gera o id para vincular os anexos
            salvar_anexos(arquivos, duvida_id=duvida.id)
            db.session.commit()
            flash("Sua dúvida foi publicada!", "sucesso")
            return redirect(url_for("ver_duvida", duvida_id=duvida.id))

        return render_template("nova_duvida.html", materias=materias, form=request.form)

    return render_template("nova_duvida.html", materias=materias, form=request.form)


@app.route("/duvida/<int:duvida_id>", methods=["GET", "POST"])
@login_required
def ver_duvida(duvida_id):
    duvida = db.get_or_404(Duvida, duvida_id)

    if not pode_acessar(duvida):
        abort(403)

    if request.method == "POST":
        # aluno autor e professores da matéria podem responder quantas vezes quiserem
        corpo = request.form.get("corpo", "").strip()
        if not corpo:
            flash("A mensagem não pode ficar em branco.", "erro")
            return redirect(url_for("ver_duvida", duvida_id=duvida.id))

        arquivos, erro_arquivo = validar_arquivos(request.files.getlist("anexos"))
        if erro_arquivo:
            flash(erro_arquivo, "erro")
            return redirect(url_for("ver_duvida", duvida_id=duvida.id))

        resposta = Resposta(corpo=corpo, autor_id=current_user.id, duvida_id=duvida.id)
        db.session.add(resposta)
        db.session.flush()
        salvar_anexos(arquivos, resposta_id=resposta.id)
        db.session.commit()
        flash("Mensagem publicada.", "sucesso")
        return redirect(url_for("ver_duvida", duvida_id=duvida.id))

    return render_template("duvida.html", duvida=duvida)


@app.route("/anexo/<int:anexo_id>")
@login_required
def baixar_anexo(anexo_id):
    anexo = db.get_or_404(Anexo, anexo_id)
    if not pode_acessar(anexo.duvida_pai):
        abort(403)

    resposta = send_from_directory(
        UPLOAD_DIR, anexo.nome_arquivo,
        as_attachment=not anexo.eh_imagem,  # imagens abrem no navegador; o resto baixa
        download_name=anexo.nome_original,
    )
    resposta.headers["X-Content-Type-Options"] = "nosniff"
    return resposta


@app.errorhandler(413)
def arquivo_grande(e):
    flash("Os arquivos enviados são grandes demais (máximo de 10 MB cada).", "erro")
    return redirect(request.referrer or url_for("dashboard"))


@app.errorhandler(403)
def acesso_negado(e):
    return render_template("403.html"), 403


# ----------------------- CRIAÇÃO DO BANCO (SÓ SQLITE) -----------------------

def banco_desatualizado():
    """True se existir um duvidas.db criado com o esquema antigo."""
    if not os.path.exists(DB_PATH):
        return False
    con = sqlite3.connect(DB_PATH)
    try:
        tabelas = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "duvida" not in tabelas:
            return False
        colunas = {r[1] for r in con.execute("PRAGMA table_info(duvida)")}
        return "materia_id" not in colunas
    finally:
        con.close()


def criar_banco():
    # No Postgres/MySQL as tabelas são criadas pelas migrações ("flask db upgrade").
    if CURRENT_DATABASE != "sqlite":
        return

    # O esquema mudou (matérias viraram uma tabela). Se houver um banco antigo,
    # guardamos uma cópia de segurança e criamos um novo.
    if banco_desatualizado():
        backup = DB_PATH + ".antigo"
        if os.path.exists(backup):
            os.remove(backup)
        os.rename(DB_PATH, backup)
        print(f"[aviso] Banco antigo movido para {backup}; um novo foi criado.")
    with app.app_context():
        db.create_all()
    corrigir_horarios_antigos()


def corrigir_horarios_antigos():
    """Uma única vez: registros antigos foram salvos em UTC; converte para Brasília (-3h)."""
    con = sqlite3.connect(DB_PATH)
    try:
        if con.execute("PRAGMA user_version").fetchone()[0] < 1:
            for tabela in ("duvida", "resposta"):
                con.execute(f"UPDATE {tabela} SET criada_em = datetime(criada_em, '-3 hours')")
            con.execute("PRAGMA user_version = 1")
            con.commit()
    finally:
        con.close()


if __name__ == "__main__":
    criar_banco()
    app.run(debug=True)