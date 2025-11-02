# utils.py
from datetime import datetime

def format_movie(movie):
    # movie expected like SELECT * FROM movies
    # index mapping: 0:id,1:movie_id,2:title,3:description,4:trailer_file_id,5:full_file_id,6:duration,7:size_mb,8:type,9:price,10:added_date
    info = f"🎬 <b>{movie[2]}</b>\n\n"
    info += f"🕐 Davomiylik: {movie[6]}s\n"
    info += f"💾 Hajm: {movie[7]} MB\n"
    info += f"📂 Tasnif: {movie[8]}\n"
    if movie[8] == "paid":
        info += f"💰 Narx: {movie[9]} so‘m\n"
        info += "🎥 Quyida qisqa treylerni tomosha qiling 👇"
    info += f"\n\n🗓 Qo‘shilgan sana: {movie[10]}"
    return info

def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")
