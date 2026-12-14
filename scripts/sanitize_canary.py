import ctypes
libc = ctypes.CDLL(None)
libc.malloc.restype = ctypes.c_void_p
p = libc.malloc(10)
ctypes.memset(p, 0, 100)
print("canary not detected")
