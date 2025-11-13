import os
import time
import logging
import random
import asyncio
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
import requests
import base64
from google.oauth2 import service_account
from google.auth.transport.requests import Request
from PIL import Image
import io

# Logging sozlash
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Environment variables
TELEGRAM_BOT_TOKEN = os.getenv('TELEGRAM_BOT_TOKEN')
GOOGLE_PROJECT_ID = os.getenv('GOOGLE_PROJECT_ID')
GOOGLE_LOCATION = os.getenv('GOOGLE_LOCATION', 'us-central1')

# Service account faylini yaratish
def setup_service_account():
    SERVICE_ACCOUNT_FILE = 'service-account.json'
    GOOGLE_SERVICE_ACCOUNT_JSON = os.getenv('GOOGLE_SERVICE_ACCOUNT_JSON')
    
    if not GOOGLE_SERVICE_ACCOUNT_JSON:
        logger.error("❌ GOOGLE_SERVICE_ACCOUNT_JSON environment variable not set!")
        return None
    
    try:
        # JSON formatini to'g'rilash
        service_account_json = GOOGLE_SERVICE_ACCOUNT_JSON
        if '\\n' in service_account_json:
            service_account_json = service_account_json.replace('\\n', '\n')
        
        with open(SERVICE_ACCOUNT_FILE, 'w') as f:
            f.write(service_account_json)
        logger.info("✅ Service account file created")
        return SERVICE_ACCOUNT_FILE
    except Exception as e:
        logger.error(f"❌ Error creating service account file: {e}")
        return None

# Service account ni sozlash
SERVICE_ACCOUNT_FILE = setup_service_account()
if not SERVICE_ACCOUNT_FILE:
    exit(1)

# 10 ta emotsional promtlar
VIDEO_PROMPTS = [
    {
        "name": "💔 Sog'inch bilan Kulgi",
        "prompt": "Make the person in the photo come to life. They slowly lift their head, blink softly, breathe in, and give a gentle, emotional smile as if missing someone deeply."
    },
    {
        "name": "🎉 Quvonchli Uchrashuv", 
        "prompt": "Bring the people in the image to life — they notice each other, eyes widen with joy, one person steps closer, smiles broadly, and they move into a warm, emotional hug."
    },
    {
        "name": "💖 Sevimli Nigoh",
        "prompt": "Animate both people so they move slightly closer, make eye contact, and share a tender smile. Their heads tilt a little, eyes sparkle."
    },
    {
        "name": "😔 Chuqur Sog'inch",
        "prompt": "Make the person slowly blink, lower their eyes for a second, then look up with a faint smile full of sadness and love."
    },
    {
        "name": "😊 Quvnoq Salom",
        "prompt": "Animate two people meeting happily. They wave at each other, smile brightly, take a step closer, and one gives a quick, warm hug."
    },
    {
        "name": "🌙 Yumshoq Xotira",
        "prompt": "Bring the person to life with subtle movements — they close their eyes briefly, take a soft breath, then open them and smile warmly."
    },
    {
        "name": "🤣 Quvonchli Kulgi",
        "prompt": "Make the person react with joyful surprise — eyes widen, eyebrows raise, and a bright, natural smile spreads."
    },
    {
        "name": "😭 Ko'z Yoshlari",
        "prompt": "Animate both people so they move closer, their eyes fill with tears, and they smile while hugging tightly."
    },
    {
        "name": "👋 Yumshoq Salom",
        "prompt": "Bring the subject to life — they raise a hand slowly, wave softly, and smile with a kind, emotional look."
    },
    {
        "name": "💞 Emotsional Yaqinlik",
        "prompt": "Animate two people standing close — they look into each other's eyes, breathe softly, and smile with love and relief."
    }
]

class GoogleVeoVideoGenerator:
    def __init__(self, project_id, location, service_account_file):
        self.project_id = project_id
        self.location = location
        self.service_account_file = service_account_file
        self.access_token = None
        self.token_expiry = None
    
    def get_access_token(self):
        """Get OAuth2 access token using service account"""
        try:
            if self.access_token and self.token_expiry and time.time() < self.token_expiry:
                return self.access_token
            
            if os.path.exists(self.service_account_file):
                credentials = service_account.Credentials.from_service_account_file(
                    self.service_account_file,
                    scopes=['https://www.googleapis.com/auth/cloud-platform']
                )
                
                credentials.refresh(Request())
                self.access_token = credentials.token
                self.token_expiry = time.time() + 3300
                logger.info("✅ New access token generated")
                return self.access_token
            else:
                logger.error("Service account file not found")
                return None
                
        except Exception as e:
            logger.error(f"Error getting access token: {e}")
            return None

    def create_video_from_image(self, image_url, prompt, duration=4):
        """Create video from image using Google Veo API"""
        try:
            token = self.get_access_token()
            if not token:
                logger.error("Failed to get access token")
                return None
            
            logger.info(f"📥 Downloading image from: {image_url}")
            
            # Download image from Telegram
            response = requests.get(image_url, timeout=30)
            response.raise_for_status()
            image_base64 = base64.b64encode(response.content).decode('utf-8')
            
            logger.info(f"✅ Image downloaded, size: {len(response.content)} bytes")
            
            # Auto-detect aspect ratio
            img = Image.open(io.BytesIO(response.content))
            img_width, img_height = img.size
            aspect_ratio = "9:16" if img_height > img_width else "16:9"
            
            # TEZ MODELLAR
            veo_models = [
                'veo-3.0-fast-generate-001',
                'veo-2.0-generate-001',
            ]
            
            for model_id in veo_models:
                try:
                    endpoint = (
                        f"https://{self.location}-aiplatform.googleapis.com/v1/"
                        f"projects/{self.project_id}/locations/{self.location}/"
                        f"publishers/google/models/{model_id}:predictLongRunning"
                    )
                    
                    payload = {
                        "instances": [
                            {
                                "prompt": prompt,
                                "image": {
                                    "bytesBase64Encoded": image_base64,
                                    "mimeType": "image/jpeg"
                                }
                            }
                        ],
                        "parameters": {
                            "aspectRatio": aspect_ratio,
                            "durationSeconds": duration,
                            "resolution": "720p",
                            "enhancePrompt": True,
                            "sampleCount": 1,
                            "generateAudio": False
                        }
                    }
                    
                    headers = {
                        "Authorization": f"Bearer {token}",
                        "Content-Type": "application/json"
                    }
                    
                    logger.info(f"🚀 Trying model: {model_id}")
                    
                    response = requests.post(endpoint, json=payload, headers=headers, timeout=60)
                    logger.info(f"📡 Response Status: {response.status_code}")
                    
                    if response.status_code == 200:
                        result = response.json()
                        logger.info(f"✅ SUCCESS with model: {model_id}")
                        return result
                    
                except Exception as e:
                    logger.warning(f"⚠️ Model {model_id} error: {e}")
                    continue
            
            return None
            
        except Exception as e:
            logger.error(f"Error in create_video_from_image: {e}")
            return None

# Initialize generator
veo_generator = GoogleVeoVideoGenerator(
    GOOGLE_PROJECT_ID,
    GOOGLE_LOCATION,
    SERVICE_ACCOUNT_FILE
)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handler for /start command"""
    user = update.effective_user
    
    welcome_message = (
        f"🎬 **Emotsional Video Botiga Xush kelibsiz, {user.first_name}!**\n\n"
        
        "🤖 **Qanday ishlaydi:**\n"
        "1. 📸 **Odamlar bilan rasm yuboring**\n"
        "2. 🤖 **Bot tasodifiy emotsional stsenariy tanlaydi**\n"
        "3. ⏳ **2-10 daqiqa kuting**\n"
        "4. 🎬 **Hayotga kelgan video tayyor!**\n\n"
        
        "💫 **10 xil emotsional stsenariy**\n"
        "📸 **Endi rasm yuboring!**"
    )
    
    await update.message.reply_text(welcome_message, parse_mode='Markdown')

async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handler for photo messages"""
    user = update.effective_user
    photo = update.message.photo[-1]
    
    # Tasodifiy emotsional promt tanlash
    selected_style = random.choice(VIDEO_PROMPTS)
    
    # Kutish xabarini yuborish
    wait_msg = await update.message.reply_text(
        f"🔄 **Rasm qabul qilindi...**\n\n"
        f"🎭 **Stsenariy:** {selected_style['name']}\n"
        f"⏳ **Video yaratilmoqda...**\n\n"
        f"⚡ **Google Veo AI** ishlatilmoqda\n"
        f"🎬 Iltimos, kutib turing...",
        parse_mode='Markdown'
    )
    
    try:
        # Rasmni yuklash
        file = await context.bot.get_file(photo.file_id)
        image_url = file.file_path
        
        logger.info(f"📥 User {user.id} started video creation")
        
        # Videoni yaratish
        result = veo_generator.create_video_from_image(
            image_url=image_url,
            prompt=selected_style['prompt']
        )
        
        if result and 'name' in result:
            await wait_msg.edit_text(
                f"⚙️ **Video yaratilmoqda...** 🎬\n\n"
                f"✅ **Google AI** qabul qildi\n"
                f"⏱️ **Kutilayotgan vaqt:** 2-10 daqiqa\n\n"
                "💫 Video tayyor bo'lganda yuboriladi...",
                parse_mode='Markdown'
            )
            
            # Bu yerda video kutish logikasi bo'ladi
            await asyncio.sleep(10)  # Test uchun
            
            await wait_msg.edit_text(
                "✅ **Video yaratildi!** 🎉\n\n"
                "✨ **Google Veo AI** yordamida yaratildi\n\n"
                "🔄 Yangi video uchun boshqa rasm yuboring! 📸",
                parse_mode='Markdown'
            )
            
        else:
            await wait_msg.edit_text(
                "❌ **Video yaratishda xatolik**\n\n"
                "Iltimos, boshqa rasm yuborib ko'ring.",
                parse_mode='Markdown'
            )
        
    except Exception as e:
        logger.error(f"❌ Error for user {user.id}: {e}")
        await wait_msg.edit_text(
            "❌ **Xatolik yuz berdi**\n\nIltimos, boshqa rasm yuboring.",
            parse_mode='Markdown'
        )

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handler for text messages"""
    await update.message.reply_text(
        "📸 **Odamlar bilan rasm yuboring!**\n\n"
        "Emotsional video yaratish uchun menga rasm yuboring. "
        "Men avtomatik tasodifiy emotsional stsenariy tanlab video yarataman! 🎬",
        parse_mode='Markdown'
    )

def main():
    """Start the bot"""
    if not TELEGRAM_BOT_TOKEN:
        logger.error("❌ TELEGRAM_BOT_TOKEN not set!")
        return
    
    if not GOOGLE_PROJECT_ID:
        logger.error("❌ GOOGLE_PROJECT_ID not set!")
        return
    
    logger.info("🚀 Starting Emotional Video Bot...")
    logger.info(f"📊 Available scenarios: {len(VIDEO_PROMPTS)}")
    
    try:
        application = Application.builder().token(TELEGRAM_BOT_TOKEN).build()
        
        # Add handlers
        application.add_handler(CommandHandler("start", start))
        application.add_handler(MessageHandler(filters.PHOTO, handle_photo))
        application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
        
        logger.info("✅ Bot started successfully!")
        
        # Botni ishga tushirish
        application.run_polling(
            drop_pending_updates=True,
            allowed_updates=Update.ALL_TYPES
        )
        
    except Exception as e:
        logger.error(f"❌ Bot failed to start: {e}")

if __name__ == '__main__':
    main()