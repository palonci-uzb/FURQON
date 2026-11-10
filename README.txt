FURQON: serverdan o'zbekcha ovoz (Furqon gapiradi)

1) YANGI FAYL (to'g'ridan-to'g'ri nusxalang):
   furqon/ai/tts.py

2) O'ZGARGAN FAYLLAR: ularni almashtirmang, o'zgarishlar tts_changes.patch ichida.
   Loyiha papkasida (git bo'lsa):   git apply --3way tts_changes.patch
   Yoki oddiy:                      patch -p1 < tts_changes.patch
   Patch faqat shu qatorlarni qo'shadi, sizning boshqa o'zgarishlaringiz saqlanadi.
   Qo'lda qo'shmoqchi bo'lsangiz, "+" bilan boshlangan qatorlarni tegishli joyga qo'ying.

   - requirements.txt: edge-tts>=6.1.9
   - furqon/chat_api.py: "from .ai import tts as tts_mod" va /api/v1/tts endpointi
   - HomeActivity.java: speak() endi serverdan MP3 oladi, bo'lmasa telefon TTS'iga tushadi

3) Render: qo'shimcha kalit kerak emas. Ixtiyoriy: TTS_VOICE=uz-UZ-SardorNeural (erkak ovoz).
   Keyin Render'ni deploy qiling va APK'ni qayta yig'ing.
