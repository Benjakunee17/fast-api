# Async FastAPI Items API

API สำหรับจัดการ "items" (สินค้า) เขียนด้วย **FastAPI แบบ async** มีระบบสมัครสมาชิก/login ด้วย JWT,
item แต่ละชิ้นมีเจ้าของ, ใช้ฐานข้อมูลจริง (SQLite / PostgreSQL), จัดการโครงสร้างตารางด้วย Alembic,
รันด้วย Docker ได้ และมี CI ตรวจโค้ดอัตโนมัติ

README นี้ไม่ได้บอกแค่ "รันยังไง" แต่อธิบายด้วยว่า **แต่ละส่วนมีไว้ทำไม** เพื่อให้เข้าใจหลักการทำงานทั้งระบบ

---

## สารบัญ

1. [เริ่มใช้งานเร็วที่สุด](#1-เริ่มใช้งานเร็วที่สุด)
2. [โครงสร้างโปรเจกต์](#2-โครงสร้างโปรเจกต์)
3. [รายการ API](#3-รายการ-api)
4. [ตัวอย่างการใช้งานด้วย curl](#4-ตัวอย่างการใช้งานด้วย-curl)
5. [หลักการทำงาน (ทำไมถึงทำแบบนี้)](#5-หลักการทำงาน-ทำไมถึงทำแบบนี้)
6. [การตั้งค่า (.env)](#6-การตั้งค่า-env)
7. [Migration ด้วย Alembic](#7-migration-ด้วย-alembic)
8. [รันด้วย Docker](#8-รันด้วย-docker)
9. [ทดสอบและ CI](#9-ทดสอบและ-ci)
10. [แก้ปัญหาที่เจอบ่อย](#10-แก้ปัญหาที่เจอบ่อย)
11. [ข้อจำกัดและสิ่งที่ทำต่อได้](#11-ข้อจำกัดและสิ่งที่ทำต่อได้)

---

## 1. เริ่มใช้งานเร็วที่สุด

ต้องมี Python 3.13+ (โปรเจกต์ทดสอบกับ 3.14)

```bash
cd fast-api
python3 -m venv .venv
source .venv/bin/activate          # เปิดใช้ virtual environment
pip install -r requirements.txt    # ติดตั้ง dependencies
cp .env.example .env               # สร้างไฟล์ตั้งค่า (แล้วแก้ SECRET_KEY)
alembic upgrade head               # สร้างตารางในฐานข้อมูล
uvicorn app.main:app --reload      # เริ่ม server
```

จากนั้นเปิด <http://127.0.0.1:8000/docs> จะเห็นหน้า Swagger UI ที่ลองยิงทุก endpoint ได้เลย

> **ทำไมต้อง `alembic upgrade head`?** แอปไม่สร้างตารางเอง ตารางทั้งหมดถูกสร้างจากไฟล์ migration
> (อธิบายในข้อ 7) ถ้าข้ามขั้นนี้จะได้ error `no such table`

> **ทำไมต้อง `source .venv/bin/activate`?** Virtual environment แยก library ของโปรเจกต์นี้ออกจากส่วนอื่นในเครื่อง
> ทำให้ version ไม่ชนกัน ต้อง activate ทุกครั้งที่เปิด terminal ใหม่

---

## 2. โครงสร้างโปรเจกต์

```
fast-api/
├── app/
│   ├── main.py          # กำหนด routes (URL ต่างๆ ของ API)
│   ├── auth.py          # routes เรื่อง login / สมัคร / refresh / logout
│   ├── security.py      # hash รหัสผ่าน, สร้าง/ตรวจ token, ตรวจว่า "ใคร login อยู่"
│   ├── schemas.py       # รูปแบบข้อมูลเข้า-ออก API (Pydantic) พร้อม validation
│   ├── models.py        # โครงสร้างตารางในฐานข้อมูล (SQLAlchemy)
│   ├── repository.py    # โค้ดที่คุยกับฐานข้อมูล (query / insert / update / delete)
│   ├── database.py      # สร้าง connection และ session ไปยังฐานข้อมูล
│   └── config.py        # อ่านค่าตั้งค่าจาก .env
├── migrations/          # ไฟล์ Alembic: ประวัติการเปลี่ยนโครงสร้างตาราง
├── tests/               # test อัตโนมัติ
├── .github/workflows/ci.yml   # CI: รัน test บน GitHub ทุกครั้งที่ push
├── Dockerfile           # สูตรสร้าง image ของแอป
├── docker-compose.yml   # รันแอป + PostgreSQL พร้อมกันด้วยคำสั่งเดียว
├── alembic.ini          # ตั้งค่า Alembic
├── requirements.txt     # รายการ library
├── pytest.ini           # ตั้งค่า pytest
├── .env.example         # ตัวอย่างไฟล์ตั้งค่า (commit ได้)
└── .env                 # ค่าตั้งค่าจริง (ห้าม commit มีความลับ)
```

### ทำไมแยกไฟล์เยอะ?

แยกตาม **หน้าที่** (separation of concerns) เพื่อให้แก้ส่วนหนึ่งโดยไม่กระทบส่วนอื่น:

| ชั้น | ไฟล์ | หน้าที่เดียวของมัน |
|---|---|---|
| รับ-ส่ง HTTP | `main.py`, `auth.py` | รับ request, ตรวจสิทธิ์, ตอบ status code |
| รูปแบบข้อมูล | `schemas.py` | บอกว่าข้อมูลที่รับ/ส่งหน้าตาเป็นอย่างไร และตรวจความถูกต้อง |
| เข้าถึงข้อมูล | `repository.py` | คุยกับ DB เท่านั้น |
| โครงสร้างตาราง | `models.py` | บอกว่า DB มีตารางอะไร คอลัมน์อะไร |

ข้อดีที่เห็นได้จริง: ตอนเราเปลี่ยนจาก "เก็บข้อมูลใน memory" เป็น "เก็บใน SQLite/PostgreSQL"
แก้แค่ `repository.py` กับ `models.py` ส่วน routes แทบไม่ต้องแก้

---

## 3. รายการ API

| Method | Path | ต้อง login? | หน้าที่ |
|---|---|---|---|
| GET | `/health` | ไม่ | เช็คว่า server ยังทำงาน |
| POST | `/auth/register` | ไม่ | สมัครสมาชิก (username ≥ 3 ตัว, password ≥ 8 ตัว) |
| POST | `/auth/token` | ไม่ | login ได้ `access_token` + `refresh_token` |
| POST | `/auth/refresh` | ไม่ (ใช้ refresh token) | แลก refresh token เป็นชุด token ใหม่ |
| POST | `/auth/logout` | ไม่ (ใช้ refresh token) | ยกเลิก refresh token |
| GET | `/auth/me` | ใช่ | ดูข้อมูลตัวเอง |
| GET | `/items` | ไม่ | ดู item ทั้งหมดของทุกคน (`?skip=&limit=`) |
| GET | `/items/mine` | ใช่ | ดูเฉพาะ item ของตัวเอง |
| GET | `/items/{id}` | ไม่ | ดู item ตัวเดียว (404 ถ้าไม่มี) |
| POST | `/items` | ใช่ | สร้าง item (เจ้าของ = คนที่ login) |
| PATCH | `/items/{id}` | ใช่ + เป็นเจ้าของ | แก้บางฟิลด์ |
| DELETE | `/items/{id}` | ใช่ + เป็นเจ้าของ | ลบ |

**Status code ที่จะเจอ:** `200/201/204` สำเร็จ · `401` ไม่ได้ login หรือ token ผิด/หมดอายุ ·
`403` login แล้วแต่ไม่ใช่เจ้าของ · `404` ไม่เจอ · `409` username ซ้ำ · `422` ข้อมูลที่ส่งไม่ผ่าน validation

---

## 4. ตัวอย่างการใช้งานด้วย curl

เปิด terminal ที่สองระหว่างที่ server รันอยู่

```bash
# 1) สมัครสมาชิก
curl -X POST http://127.0.0.1:8000/auth/register \
  -H "Content-Type: application/json" \
  -d '{"username":"alice","password":"password123"}'

# 2) login แล้วเก็บ token ไว้ในตัวแปร
RESP=$(curl -s -X POST http://127.0.0.1:8000/auth/token \
  -d "username=alice&password=password123")
TOKEN=$(echo $RESP   | python3 -c "import sys,json;print(json.load(sys.stdin)['access_token'])")
REFRESH=$(echo $RESP | python3 -c "import sys,json;print(json.load(sys.stdin)['refresh_token'])")

# 3) สร้าง item (ต้องแนบ token)
curl -X POST http://127.0.0.1:8000/items \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"name":"pen","price":1.5}'

# 4) ดู item ทั้งหมด (ไม่ต้อง login) / ดูเฉพาะของตัวเอง
curl http://127.0.0.1:8000/items
curl http://127.0.0.1:8000/items/mine -H "Authorization: Bearer $TOKEN"

# 5) แก้ราคา / ลบ
curl -X PATCH http://127.0.0.1:8000/items/1 \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"price":2}'
curl -i -X DELETE http://127.0.0.1:8000/items/1 -H "Authorization: Bearer $TOKEN"

# 6) access token หมดอายุ (30 นาที) -> ขอชุดใหม่ด้วย refresh token
curl -X POST http://127.0.0.1:8000/auth/refresh \
  -H "Content-Type: application/json" \
  -d "{\"refresh_token\":\"$REFRESH\"}"
```

ตัวแปร `$TOKEN` อยู่ได้เฉพาะ terminal นั้น ถ้าเปิดอันใหม่ต้อง login ใหม่
ถ้าใช้หน้า `/docs` ให้กดปุ่ม **Authorize** มุมขวาบนแล้วใส่ username/password ได้เลย

---

## 5. หลักการทำงาน (ทำไมถึงทำแบบนี้)

### 5.1 ทำไมต้อง async?

Server ต้องรอสิ่งที่ "ช้า" บ่อยมาก เช่น รอฐานข้อมูลตอบ ถ้าเขียนแบบ synchronous ระหว่างรอ
server จะ "ยืนรอเฉยๆ" ทำให้ request อื่นต้องต่อคิว

แบบ **async** (`async def` / `await`) บอก Python ว่า "ระหว่างรอตรงนี้ ไปทำ request อื่นก่อนได้"
server ตัวเดียวจึงรับคนหลายคนพร้อมกันได้โดยไม่ต้องเปิด thread เพิ่ม

```python
item = await repo.get(item_id)   # รอ DB อยู่ แต่ server ไม่ค้าง รับ request อื่นต่อได้
```

กฎสำคัญ: ถ้าใช้ async ทั้งสายต้อง async ให้ตลอด จึงใช้ **SQLAlchemy async** + driver
`aiosqlite` (SQLite) / `asyncpg` (PostgreSQL) ถ้าไปเรียกฟังก์ชันที่ "บล็อก" กลางทาง async จะเสียประโยชน์ทั้งหมด

ตัวอย่างในโปรเจกต์: การ hash รหัสผ่านกินเวลา CPU นาน จึงถูกโยนไปรันใน thread แยก
(`asyncio.to_thread` ใน `security.py`) เพื่อไม่ให้ event loop ค้างตอนมีคน login

### 5.2 Request หนึ่งครั้งเดินทางอย่างไร

ตัวอย่าง `PATCH /items/1`:

```
Client
  │  PATCH /items/1  +  Authorization: Bearer <token>  +  {"price": 2}
  ▼
FastAPI (main.py)
  ├─ get_current_user  : ถอด token -> รู้ว่าเป็น alice            (security.py)
  ├─ get_owned_item    : โหลด item 1 -> เช็คว่า alice เป็นเจ้าของ   ถ้าไม่ใช่ -> 403
  ├─ ItemUpdate        : ตรวจว่า {"price": 2} ถูกรูปแบบ           ถ้าผิด -> 422
  ▼
Repository (repository.py)  ->  แก้ข้อมูลใน DB
  ▼
Response (Item schema)  ->  ส่ง JSON กลับ
```

### 5.3 Dependency Injection (`Depends`)

`Depends(...)` คือให้ FastAPI "เตรียมของให้" function ก่อนเรียกมัน เช่น session ของ DB,
user ที่ login อยู่ แทนที่เราจะสร้างเองทุกครั้งในทุก route

```python
async def create_item(data: ItemCreate,
                      repo: ItemRepository = Depends(get_repo),
                      user: UserModel = Depends(get_current_user)):
```

ประโยชน์: route สั้นและอ่านง่าย, ใช้ซ้ำได้ (เช่น `get_owned_item` ใช้ทั้ง PATCH และ DELETE),
และตอนเขียน test สลับของจริงเป็นของปลอมได้ (test ในโปรเจกต์สลับไปใช้ SQLite ใน memory)

### 5.4 Validation ด้วย Pydantic

`schemas.py` กำหนดกฎ เช่น `price` ต้อง > 0, `name` ยาว 1-100 ตัว ถ้าส่งมาผิดกฎ
FastAPI ตอบ `422` พร้อมบอกว่าฟิลด์ไหนผิด **โดยไม่ต้องเขียน if เช็คเอง** และ route ได้ข้อมูลที่ถูกต้องแล้วเสมอ

แยก schema เป็น `ItemCreate` (ตอนสร้าง), `ItemUpdate` (ฟิลด์ optional ตอนแก้บางส่วน), `Item` (ตอนตอบกลับ)
เพราะข้อมูล "เข้า" กับ "ออก" ไม่เหมือนกัน เช่น client ไม่ควรกำหนด `id` หรือ `owner_id` เอง

### 5.5 ระบบ login: JWT และ refresh token

**ปัญหา:** HTTP ไม่จำว่าใครเป็นใคร ทุก request ต้องพิสูจน์ตัวตนใหม่ แต่จะส่งรหัสผ่านทุกครั้งก็ไม่ปลอดภัย

**ทางแก้:** login ครั้งเดียวด้วยรหัสผ่าน แล้วรับ "บัตรผ่าน" (token) ไปแนบกับ request ถัดๆ ไป

- **รหัสผ่านไม่เก็บตรงๆ** เก็บเป็น hash (argon2) ต่อให้ฐานข้อมูลรั่ว ก็ย้อนกลับเป็นรหัสผ่านไม่ได้
- **Access token (JWT, อายุ 30 นาที):** เป็นข้อความที่ server เซ็นลายเซ็นด้วย `SECRET_KEY` ข้างในบอกว่าเป็นของ user ไหน
  server ตรวจลายเซ็นก็เชื่อได้เลยโดยไม่ต้องถาม DB ว่าใครเป็นใคร ถ้าใครแก้เนื้อหา ลายเซ็นจะพัง
- **ทำไมอายุสั้น?** ถ้า token หลุด อันตรายอยู่ได้แค่ไม่นาน
- **Refresh token (อายุ 7 วัน):** อายุสั้นแปลว่าต้อง login ใหม่ทุก 30 นาที น่ารำคาญ
  จึงมีอีกใบไว้ "ขอ access token ใบใหม่" โดยไม่ต้องกรอกรหัสผ่านอีก

**ความปลอดภัยของ refresh token ในโปรเจกต์นี้**

| มาตรการ | ทำไม |
|---|---|
| เก็บเฉพาะ **hash** ใน DB | DB รั่วก็เอา token ไปใช้ไม่ได้ |
| **Rotation**: ใช้ได้ครั้งเดียว แลกแล้วได้ตัวใหม่ | จำกัดความเสียหายถ้าหลุด |
| **ตรวจจับการใช้ซ้ำ**: token ที่ใช้ไปแล้วถูกส่งมาอีก -> ยกเลิกทั้งหมดของ user นั้น | เดาว่ามีคนขโมย (ทั้งเจ้าของจริงและผู้ขโมยต่างมี token เดียวกัน) จึงบังคับ login ใหม่ |
| `/auth/logout` ยกเลิก token ได้ | ผู้ใช้ปิด session เองได้ |

ข้อจำกัดของ JWT: access token ที่ออกไปแล้ว ยกเลิกกลางคันไม่ได้ ใช้ได้จนหมดอายุ (นี่คือเหตุผลที่ต้องทำให้อายุสั้น)

### 5.6 Ownership (item มีเจ้าของ)

ตาราง `items` มีคอลัมน์ `owner_id` ชี้ไปที่ `users.id`

- ตอน `POST /items` ระบบใส่ `owner_id` เป็นคนที่ login ให้เอง (client ส่งมาเองไม่ได้)
- `PATCH`/`DELETE` ตรวจก่อนว่าเป็นเจ้าของ ไม่ใช่ -> `403`

ถ้าไม่มีข้อนี้ ใครที่ login ก็แก้หรือลบ item ของคนอื่นได้
ระวังลำดับ: `/items/mine` ถูกประกาศ **ก่อน** `/items/{item_id}` ใน `main.py` ถ้าสลับ FastAPI จะเอาคำว่า "mine"
ไปแปลงเป็นเลข id แล้วตอบ 422

### 5.7 ทำไมต้องมีฐานข้อมูลและ repository

ตอนแรกเก็บข้อมูลใน dict ใน memory ซึ่งหายทุกครั้งที่ restart จึงย้ายมาใช้ฐานข้อมูล
- **SQLite**: เป็นไฟล์เดียว (`app.db`) ไม่ต้องติดตั้งอะไร เหมาะตอนพัฒนา
- **PostgreSQL**: ฐานข้อมูลจริงสำหรับ production (Docker ใช้ตัวนี้)

สลับได้เพียงเปลี่ยน `DATABASE_URL` ใน `.env` เพราะโค้ดคุยผ่าน SQLAlchemy

---

## 6. การตั้งค่า (.env)

ค่าตั้งค่าอยู่ในไฟล์ `.env` (อ่านโดย `app/config.py`) **ไม่เขียนค่าลงในโค้ด** เพราะ:
(1) ค่าต่างกันในแต่ละเครื่อง/สภาพแวดล้อม (2) ค่าลับอย่าง `SECRET_KEY` ห้ามหลุดขึ้น git

| ตัวแปร | ค่าเริ่มต้น | ความหมาย |
|---|---|---|
| `APP_NAME` | `Async FastAPI Demo` | ชื่อที่แสดงใน `/docs` |
| `DATABASE_URL` | `sqlite+aiosqlite:///./app.db` | ที่อยู่ฐานข้อมูล |
| `DEBUG` | `false` | `true` = แสดง SQL ทุกคำสั่งใน log |
| `SECRET_KEY` | ค่าไม่ปลอดภัยสำหรับ dev | กุญแจเซ็น JWT **ต้องเปลี่ยนเป็นค่าสุ่มเสมอ** |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `30` | อายุ access token |
| `REFRESH_TOKEN_EXPIRE_DAYS` | `7` | อายุ refresh token |
| `LOGIN_RATE_LIMIT` | `5/minute` | จำนวนครั้งที่เรียก `/auth/token` ได้ต่อ IP |

สร้าง `SECRET_KEY` ที่ปลอดภัย: `openssl rand -hex 32`

ตัวอย่าง `DATABASE_URL` ของ PostgreSQL: `postgresql+asyncpg://user:pass@localhost:5432/dbname`

ลำดับความสำคัญ: environment variable ชนะค่าในไฟล์ `.env` เช่น `DEBUG=true uvicorn app.main:app`

> `.env` อยู่ใน `.gitignore` แล้ว ให้ commit แค่ `.env.example`

---

## 7. Migration ด้วย Alembic

**ปัญหา:** ตารางในฐานข้อมูลคือสิ่งที่ "มีอยู่แล้วพร้อมข้อมูล" ถ้าวันหนึ่งอยากเพิ่มคอลัมน์ใน `models.py`
การแก้โค้ดอย่างเดียวไม่ทำให้ตารางจริงเปลี่ยน และจะลบตารางสร้างใหม่ก็ไม่ได้เพราะข้อมูลหาย

**ทางแก้:** Alembic เก็บ "ประวัติการเปลี่ยนโครงสร้าง" เป็นไฟล์ใน `migrations/versions/` เหมือน git ของโครงสร้างตาราง
แต่ละไฟล์มี `upgrade()` (เปลี่ยนไปข้างหน้า) และ `downgrade()` (ย้อนกลับ) และฐานข้อมูลจำว่าตอนนี้อยู่ version ไหน

migration ที่มีตอนนี้: `create items and users` → `add owner to items` → `add refresh tokens`

```bash
# หลังแก้ app/models.py ให้สร้าง migration อัตโนมัติ
alembic revision --autogenerate -m "add category to items"

# เปิดไฟล์ที่ได้ใน migrations/versions/ ตรวจก่อนเสมอ แล้ว apply
alembic upgrade head

alembic current          # ดูว่าตอนนี้อยู่ version ไหน
alembic downgrade -1     # ถอยหลัง 1 ขั้น
alembic check            # เช็คว่า models กับ migration ตรงกันไหม
```

ข้อควรระวัง:
- **ตรวจไฟล์ autogenerate ก่อน apply** Alembic เดาไม่ได้ว่าเปลี่ยนชื่อคอลัมน์ มันจะมองเป็น "ลบแล้วสร้างใหม่" (ข้อมูลหาย)
- SQLite แก้คอลัมน์ที่มีอยู่ได้จำกัด จึงเปิด `render_as_batch=True` ใน `migrations/env.py` ให้ Alembic สร้างตารางใหม่แล้วย้ายข้อมูลแทน
- Foreign key ต้อง **ตั้งชื่อ** (เช่น `fk_items_owner_id_users`) ไม่งั้น SQLite ลบ/แก้ภายหลังไม่ได้

---

## 8. รันด้วย Docker

**ทำไมใช้ Docker:** ให้ทุกเครื่องรันได้เหมือนกัน ไม่ต้องติดตั้ง Python หรือ PostgreSQL เอง
ไม่เกิดปัญหา "เครื่องฉันรันได้แต่เครื่องเธอไม่ได้"

```bash
docker compose up --build        # build แล้วรัน แอป + PostgreSQL (เปิด Docker Desktop ก่อน)
docker compose up -d --build     # รันเบื้องหลัง
docker compose logs -f api       # ดู log ของแอป
docker compose down              # หยุด (ข้อมูลยังอยู่)
docker compose down -v           # หยุด และ ลบข้อมูลฐานข้อมูลทั้งหมด
```

แล้วเปิด <http://127.0.0.1:8000/docs>

- `Dockerfile` คือสูตรสร้าง image ของแอป ติดตั้ง library ก่อนค่อย copy โค้ด
  (ถ้าแก้โค้ดอย่างเดียว Docker ใช้ชั้น library เดิมจาก cache ทำให้ build เร็ว)
  และรันด้วย user ธรรมดาไม่ใช่ root เพื่อความปลอดภัย
- `docker-compose.yml` ประกอบ 2 services: `db` (PostgreSQL มี volume `pgdata` เก็บข้อมูลถาวร)
  และ `api` (รอจน db พร้อมแล้วค่อยเริ่ม และชี้ `DATABASE_URL` ไปที่ db)
- ทุกครั้งที่ container `api` เริ่ม จะรัน `alembic upgrade head` ก่อน แล้วค่อยเริ่ม uvicorn
  ตารางจึงอัปเดตอัตโนมัติ
- รหัสผ่านฐานข้อมูล `app/app` ใน compose ใช้สำหรับ dev เท่านั้น บน production ต้องเปลี่ยน

---

## 9. ทดสอบและ CI

```bash
pytest -q
```

test อยู่ใน `tests/test_items.py` ครอบคลุม CRUD, validation, การบังคับ login, การห้ามแก้ของคนอื่น (403),
`/items/mine`, สมัคร/login และ refresh token (รวมกรณีใช้ซ้ำและ logout)

**หลักการ:** test ไม่แตะฐานข้อมูลจริง ใช้ SQLite ใน memory ที่สร้างใหม่ทุกครั้งผ่านการ override dependency `get_session`
จึงรันซ้ำกี่ครั้งก็ผลเหมือนเดิม และไม่ทำให้ข้อมูล dev เสีย

**CI** (`.github/workflows/ci.yml`) คือให้ GitHub รันตรวจให้อัตโนมัติทุกครั้งที่ push หรือเปิด pull request
เพื่อจับปัญหาก่อนมันเข้า `main` ประกอบด้วย 3 jobs:

| Job | ตรวจอะไร | ทำไม |
|---|---|---|
| `test` | รัน pytest | โค้ดยังทำงานถูก |
| `migrations` | รัน migration บน PostgreSQL จริง + `alembic check` + downgrade/upgrade | test ใช้ SQLite จึงต้องพิสูจน์ว่า PostgreSQL ใช้ได้ด้วย และจับกรณีลืมสร้าง migration |
| `docker` | build `Dockerfile` | image ยัง build ผ่าน |

---

## 10. แก้ปัญหาที่เจอบ่อย

| อาการ | สาเหตุ | วิธีแก้ |
|---|---|---|
| เปิด `/docs` ได้ `{"detail":"Not Found"}` | พอร์ต 8000 มีโปรแกรมอื่นใช้อยู่ หรือพิมพ์ path ผิด | `lsof -nP -iTCP:8000 -sTCP:LISTEN` ดูว่าใครใช้ หรือรันที่ `--port 8001` |
| `connection refused` | server ไม่ได้รันอยู่ | รัน `uvicorn app.main:app --reload` แล้วอย่าปิด terminal |
| `no such table: items` | ยังไม่รัน migration | `alembic upgrade head` |
| `401 Not authenticated` | ไม่ได้แนบ token หรือ `$TOKEN` ว่าง | login ใหม่แล้ว `echo $TOKEN` ต้องขึ้นสตริงยาวๆ |
| `429 Rate limit exceeded` | เรียก `/auth/token` เกินลิมิต (ค่าเริ่มต้น 5 ครั้ง/นาที/IP) | รอ 1 นาที หรือปรับ `LOGIN_RATE_LIMIT` ใน `.env` |
| `401 Invalid or expired token` | access token หมดอายุ (30 นาที) | ขอใหม่ด้วย `/auth/refresh` หรือ login ใหม่ |
| `403 Not your item` | login แล้วแต่ item เป็นของคนอื่น | ใช้บัญชีเจ้าของ |
| `422` | ข้อมูลที่ส่งไม่ผ่านกฎ | ดู `detail` ใน response ว่าฟิลด์ไหนผิด |
| Docker: `relation "items" already exists` | volume Postgres เก่าสร้างตารางไว้ก่อนมี Alembic | ข้อมูลไม่สำคัญ: `docker compose down -v` แล้วรันใหม่ / ต้องเก็บข้อมูล: `alembic stamp <revision ที่ตรงกับตารางตอนนั้น>` แล้ว `alembic upgrade head` |
| `address already in use` | พอร์ตถูกใช้ | เปลี่ยนพอร์ตหรือปิดโปรแกรมที่ใช้อยู่ |

---

## 11. ข้อจำกัดและสิ่งที่ทำต่อได้

**ข้อจำกัดปัจจุบัน**
- Access token ที่ออกแล้วยกเลิกกลางคันไม่ได้ ใช้ได้จนหมดอายุ
- ยังไม่มีงานลบ refresh token ที่หมดอายุออกจากตาราง (ตารางจะโตขึ้นเรื่อยๆ)
- Rate limit มีเฉพาะ `/auth/token` (5 ครั้ง/นาที/IP, ปรับด้วย `LOGIN_RATE_LIMIT`) ตัวนับเก็บใน memory จึงไม่ใช้ร่วมกันข้ามหลาย worker/server (ต้องใช้ Redis) และหลัง reverse proxy ต้องตั้งให้อ่าน IP จริง ส่วน `/auth/register` กับ `/auth/refresh` ยังไม่จำกัด
- ค่า `SECRET_KEY` และรหัสผ่าน DB ใน compose เป็นค่า dev ต้องเปลี่ยนก่อนขึ้น production
- Item เก่าที่สร้างก่อนมีระบบเจ้าของจะมี `owner_id` เป็นค่าว่าง และไม่มีใครแก้/ลบได้

**ไอเดียต่อยอด**
- Rate limit เพิ่มที่ `/auth/register`, จำกัดต่อ username และย้ายตัวนับไป Redis
- Role (admin / user) ให้ admin จัดการ item ของทุกคนได้
- ค้นหา / เรียงลำดับ / กรองใน `GET /items`
- งานล้าง token หมดอายุ (scheduled job)
- Deploy ขึ้น server จริงพร้อม HTTPS
