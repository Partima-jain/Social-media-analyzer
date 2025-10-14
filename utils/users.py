import os
import secrets
import random
import warnings
import logging
from datetime import datetime, timedelta
from typing import Optional
from passlib.context import CryptContext
from jose import JWTError, jwt
import sendgrid
import re
from sendgrid.helpers.mail import Mail
from dotenv import load_dotenv

load_dotenv()

warnings.filterwarnings("ignore", category=UserWarning, module="fer.fer")

logging.getLogger('passlib').setLevel(logging.ERROR)

pwd_context = CryptContext(
    schemes=["bcrypt"], 
    deprecated="auto",
    bcrypt__rounds=10
)

SECRET_KEY = os.getenv("JWT_SECRET")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 60 * 24 * 7

def hash_password(password: str) -> str:
    return pwd_context.hash(password)

def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    to_encode = data.copy()
    expire = datetime.utcnow() + (expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode.update({"exp": expire, "type": "access"})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

def verify_token(token: str):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        if payload.get("type") != "access":
            return None
        user_id: int = payload.get("userId")
        if user_id is None:
            return None
        return user_id
    except JWTError:
        return None


def generate_otp() -> str:
    return str(random.randint(100000, 999999))

def validate_email(email: str) -> bool:
    
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    return re.match(pattern, email) is not None

def send_email_otp(email: str, otp: str) -> bool:
    try:
        sg = sendgrid.SendGridAPIClient(api_key=os.getenv('SENDGRID_API_KEY'))
        
        plain_content = f"""
        BuildOS - Email Verification
        
        Hello,
        
        Thank you for signing up with BuildOS! To complete your registration and secure your account, please verify your email address using the OTP code below:
        
        Your OTP Code: {otp}
        
        Important: This OTP is valid for 10 minutes only. Please do not share this code with anyone for security reasons.
        
        If you didn't request this verification, please ignore this email or contact our support team.
        
        """
        
        message = Mail(
            from_email=os.getenv('SENDGRID_EMAIL'),
            to_emails=email,
            subject='Verify Your Email - Account Setup',
            plain_text_content=plain_content,
        )
        
        response = sg.send(message)
        return response.status_code == 202
        
    except Exception as e:
        print(f"Error sending email: {e}")
        return False

