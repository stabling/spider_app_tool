import pyotp

def get_OTP(secret):
    totp = pyotp.TOTP(secret)
    return totp.now()


tt = get_OTP('JFRXEULYIF4S25TYJNLWILL2MNYECMLI')
print(tt)