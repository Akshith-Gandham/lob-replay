import numpy as np
import numpy.typing as npt

def parse_chunk(
    buf: npt.NDArray[np.uint8],
    pos: int,
    want: npt.NDArray[np.uint8],
    ts: npt.NDArray[np.int64],
    kind: npt.NDArray[np.uint8],
    loc: npt.NDArray[np.uint16],
    ref: npt.NDArray[np.uint64],
    ref2: npt.NDArray[np.uint64],
    shares: npt.NDArray[np.uint32],
    price: npt.NDArray[np.uint32],
    side: npt.NDArray[np.uint8],
    aux: npt.NDArray[np.uint8],
) -> tuple[int, int, int]: ...
