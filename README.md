# Sala de Dúvidas

Site em Flask onde alunos publicam dúvidas e professores respondem.

## Como rodar (Windows)

1. Instale o Python em python.org/downloads (marque "Add python.exe to PATH").
2. Abra o PowerShell dentro da pasta do projeto e rode, um por vez:

```
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

3. Abra http://127.0.0.1:5000 no navegador.

Se o `activate` der erro de scripts desabilitados:
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`

## Estrutura

- `app.py` – rotas, modelos (Flask-SQLAlchemy) e regras do sistema
- `templates/` – páginas HTML (Jinja)
- `static/` – CSS e JavaScript (`style.css`, `password.js`, `anexos.js`)
- `uploads/` – anexos enviados (criada automaticamente)
- `duvidas.db` – banco SQLite (criado automaticamente)

## Regras principais

- Professor escolhe suas matérias no cadastro e pode alterá-las em "Minhas matérias".
- Aluno só publica dúvidas em matérias que têm professor; só os professores da matéria veem a dúvida.
- Aluno e professor respondem quantas vezes precisarem e podem anexar fotos e arquivos (até 5 por envio, 10 MB cada).
- Senha: mínimo de 6 caracteres e 1 caractere especial.
- Datas e horas no horário de Brasília.
- Depois de criar a conta, é preciso fazer login.

## Fontes

Títulos: Fredoka. Corpo: Poppins (ambas via Google Fonts, precisa de internet).
