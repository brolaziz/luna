# 1. Pythonning yengil versiyasini olamiz
FROM python:3.11-slim

# 2. Ishchi papkani belgilaymiz
WORKDIR /app

# 3. Kutubxonalar ro'yxatini ko'chiramiz va o'rnatamiz
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 4. Loyihaning barcha fayllarini (bot.py, filters_access.py va h.k.) ko'chiramiz
COPY . .

ENV TZ=Asia/Tashkent

# 5. Botni ishga tushirish buyrug'i (faqat bitta bo'lishi shart)
CMD ["python", "bot.py"]
