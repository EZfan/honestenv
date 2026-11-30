import numpy as np
p=np.full(150000,float.fromhex('0x1.9ada2ec5033c3p-33'))
p[:6325]=float.fromhex('0x1.219695e7a1d79p-16')
p[6325:6327]=float.fromhex('0x1.c816c040fd0a9p-2')
np.save('/app/dist.npy',p)
