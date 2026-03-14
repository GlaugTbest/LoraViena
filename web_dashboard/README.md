# ═══════════════════════════════════════════════
#  Águas Viena — Dashboard IoT (Django)
#  Monitoramento de Qualidade da Água via LoRa
# ═══════════════════════════════════════════════

## Estrutura

```
web_dashboard/
├── manage.py                          # Comando principal Django
├── requirements.txt                   # Dependências Python
├── aguasviena/                        # Projeto Django
│   ├── settings.py                    # Configurações (segurança, Firebase, etc.)
│   ├── urls.py                        # Rotas principais
│   ├── wsgi.py                        # WSGI para produção
│   └── asgi.py                        # ASGI
└── dashboard/                         # App principal
    ├── views.py                       # Views e endpoints API
    ├── urls.py                        # Rotas da app
    ├── firebase_service.py            # Integração Firebase Firestore
    ├── management/commands/
    │   └── serial_bridge.py           # Ponte Serial ↔ Firebase
    ├── static/dashboard/css/style.css # Estilos
    └── templates/dashboard/
        ├── base.html                  # Template base
        ├── index.html                 # Dashboard principal
        ├── relatorios.html            # Relatórios com exportação CSV
        └── login.html                 # Tela de login
```

## Instalação Rápida

```bash
# 1. Criar ambiente virtual
cd web_dashboard
python -m venv venv

# Windows
venv\Scripts\activate

# Linux/Mac
source venv/bin/activate

# 2. Instalar dependências
pip install -r requirements.txt

# 3. Configurar banco de dados e criar superusuário
python manage.py migrate
python manage.py createsuperuser

# 4. Coletar arquivos estáticos
python manage.py collectstatic --noinput

# 5. Iniciar o servidor
python manage.py runserver 0.0.0.0:8000
```

Acesse: **http://<IP-DA-MÁQUINA>:8000**

## Ponte Serial (paralelo ao servidor)

Em outro terminal, rode a ponte serial para receber dados do LoRa:

```bash
cd web_dashboard
python manage.py serial_bridge COM3
```

Ou sem argumento para detecção automática:
```bash
python manage.py serial_bridge
```

## Produção com Gunicorn (Linux)

```bash
gunicorn aguasviena.wsgi:application \
    --bind 0.0.0.0:8000 \
    --workers 3 \
    --timeout 120
```

## Variáveis de Ambiente

| Variável                | Descrição                               | Padrão                        |
|-------------------------|-----------------------------------------|-------------------------------|
| `DJANGO_SECRET_KEY`     | Chave secreta (OBRIGATÓRIO em produção) | chave padrão dev              |
| `DJANGO_DEBUG`          | Modo debug                              | `False`                       |
| `DJANGO_ALLOWED_HOSTS`  | Hosts permitidos (separados por vírgula)| `*`                           |
| `DJANGO_CSRF_ORIGINS`   | Origens CSRF confiáveis                 | `http://localhost:8000`       |
| `FIREBASE_CRED_PATH`    | Caminho do JSON de credenciais Firebase | auto-detectado                |

## Segurança

- Autenticação obrigatória (login/senha)
- CSRF protection em todos os formulários
- XSS protection via headers
- Clickjacking protection (X-Frame-Options: DENY)
- Arquivos estáticos comprimidos via WhiteNoise
- Validação e sanitização em todas as APIs
- Parâmetros limitados (hours: 1-720, freq: hour/day)
- Logging rotativo em arquivo

## Acesso na Rede

Para acessar de qualquer dispositivo na rede local:

1. No firewall do Windows, libere a porta 8000 (TCP entrada)
2. Rode: `python manage.py runserver 0.0.0.0:8000`
3. Descubra o IP local: `ipconfig` (Windows) ou `ip addr` (Linux)
4. Acesse: `http://<IP>:8000` de qualquer dispositivo
