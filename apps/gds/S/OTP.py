import pyotp

def get_OTP(secret):
    totp = pyotp.TOTP(secret)
    return totp.now()


tt = get_OTP('LBN4PDFIQQ2GFIAA')
print(tt)