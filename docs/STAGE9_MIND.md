# 9-bosqich: Aql (shaxsiy AI)

FURQON sizga qarab o'zgaradi, xatosidan o'rganadi, mavzularingizni bog'laydi. Quyida nima **haqiqatan** bor va nima yo'qligi halol aytilgan.

## Nima bu va nima emas
| Xususiyat | Qanday ishlaydi | Nima EMAS |
|---|---|---|
| **Xarakter** | 9 ta sifat (qisqalik, batafsillik, rasmiylik, iliqlik, to'g'rilik, hazil, energiya, emoji, inglizcha) 0..1. Siz aytgan iltimoslardan («qisqaroq yoz», «emojisiz») va 👍/👎 dan dalil to'planadi; dalil yetarli bo'lgach AI'ga uslub qatori qo'shiladi | AI modelining og'irliklari o'zgarmaydi: bu uslub ko'rsatmasi |
| **Xatodan o'rganish** | «yo'q, aslida…» deb tuzatsangiz yoki 👎 → **saboq** yoziladi (eng ko'pi 40), AI orqali bir gapga qisqartiriladi, keyingi javoblarga qo'shiladi | AI'ni qayta o'qitish emas |
| **Neyronlar** | Mavzular (listening, mashq…) 2 xabardan keyin neyron bo'ladi, birga kelganlari sinaps bilan bog'lanadi (Hebb), vaqt o'tib susayadi (yarim umr 30 kun) va unutiladi | Haqiqiy biologik neyron emas: assotsiativ xotira grafi |
| **Skill** | O'z buyruq zanjiringiz: `/skill new tong = /today; /tasks` → `/s tong` yoki `!tong`. Ikki buyruqni tez-tez ketma-ket yozsangiz, FURQON taklif qiladi | AI kod yoza olmaydi, faqat ruxsat etilgan buyruqlar |
| **Ovoz** | Ovozli xabar → Groq Whisper → matn → oddiy xabardek | Javob ovozli emas (matn). Ilovada TTS keyin |

## Halollik yadrosi
`O'ZGARMAS YADRO` har doim prompt'da: halol bo'l, bo'lmagan narsani «bajardim» dema. «Doim maqta», «hech qachon tanqid qilma» kabi iltimoslar rad etiladi va xarakterga ta'sir qilmaydi.

## Buyruqlar
- `/character` ko'rish · `set <sifat> <0-10>` (qulflaydi) · `unlock <sifat>` · `auto on|off` · `reset`
- `/brain` neyronlar, `/brain forget <so'z>`
- `/lessons` saboqlar va 7 kunlik texnik xatolar, `del <id>`, `clear`
- `/skill`, `/skill new nom = a; b`, `/skill del nom`, `/s nom`, `!nom`
- `/voice`, `/voice lang uz|en|ru|auto`
- Har AI javobi ostida 👍/👎 (👎 → Uzun/Qisqa/Ohang/Xato)

## Xavfsizlik
- Hammasi faqat ega uchun; tugmalar (`fb:`) ham.
- Skill ichida: faqat `ALLOWED` ro'yxati, `/control`, `/phone screenshot`, boshqa skill yo'q; faqat siz ishga tushirasiz.
- AI javobi yoki ovozdagi matn hech qachon buyruq/skill yarata olmaydi (ovoz matnidagi boshidagi `/` va `!` olib tashlanadi).
- Saboqlarga va AI'ga yuboriladigan matnga kalit/token kirmaydi (`has_secret` filtri).
- Ma'lumotlar Render'dagi SQLite'da (jadval: traits, ai_replies, lessons, neurons, seeds, synapses, skills, cmd_log).

## Sozlash
Ovoz uchun `GROQ_API_KEY` yetarli (yangi kalit kerak emas). Boshqa narsa avtomatik.

## Sinov
`python tools\test_stage9.py` (52 ta test, internetsiz).
