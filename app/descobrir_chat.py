"""Mostra o ID dos chats que mandaram mensagem pro bot. Uso: python -m app.descobrir_chat"""
import httpx

from . import config


def main() -> None:
    if not config.TELEGRAM_TOKEN:
        print("Configure o segredo TELEGRAM_TOKEN primeiro.")
        return
    r = httpx.get(f"https://api.telegram.org/bot{config.TELEGRAM_TOKEN}/getUpdates", timeout=30).json()
    if not r.get("ok"):
        print("O Telegram recusou o token:", r.get("description"))
        return
    chats = {}
    for u in r.get("result", []):
        msg = u.get("message") or u.get("channel_post") or u.get("my_chat_member") or {}
        chat = msg.get("chat")
        if chat:
            chats[chat["id"]] = chat.get("title") or chat.get("first_name") or chat.get("username") or "?"
    if not chats:
        print("Nenhuma mensagem encontrada. Mande 'oi' para o bot (ou no grupo onde ele está) e rode de novo.")
    print("\n=== CHATS ENCONTRADOS ===")
    for cid, nome in chats.items():
        print(f"  {nome}:  {cid}")
    print("Copie o número do chat que deve receber os alertas para o segredo TELEGRAM_CHAT_RADAR.")


if __name__ == "__main__":
    main()
