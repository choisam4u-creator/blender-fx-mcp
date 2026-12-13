# SPDX-License-Identifier: MIT
"""블렌더가 돌려주는 글을 푸는 두 곳을 Atheris(libFuzzer)로 흔든다.

- server.parse_results / parse_result: 레시피 출력의 FX_RESULT 줄(앱 수신기 응답이나 headless 블렌더 표준 출력)
- bridge._decode: 수신기 애드온이 소켓으로 보낸 바이트

둘 다 밖(블렌더·애드온)에서 온 글이라, 어떤 입력에도 BlenderError(사용자에게 해결법을 보여 주는 오류) 말고는
예외가 새면 안 된다. 블렌더가 줄 중간에 죽어 잘린 줄, 다른 프로그램이 섞어 찍은 줄, 아주 깊은 JSON 이 그 예다.

돌리기(리눅스·macOS, 파이썬 3.11):
    uvx --python 3.11 --with atheris==3.0.0 --with-editable . python fuzz/fuzz_parsers.py -max_total_time=60
"""
import sys

import atheris

with atheris.instrument_imports():
    from blender_fx_mcp import bridge, server
    from blender_fx_mcp.bridge import BlenderError


def test_one_input(data: bytes) -> None:
    fdp = atheris.FuzzedDataProvider(data)
    which = fdp.ConsumeIntInRange(0, 2)
    if which == 0:
        # 시드가 없어도 결과 줄 꼴을 자주 만들게 앞에 붙인다
        text = "FX_RESULT " + fdp.ConsumeUnicodeNoSurrogates(len(data))
    elif which == 1:
        text = fdp.ConsumeUnicodeNoSurrogates(len(data))
    else:
        try:
            got = bridge._decode(fdp.ConsumeBytes(len(data)))
        except BlenderError:
            return
        assert got is None or isinstance(got, dict)
        return
    results = server.parse_results(text)
    assert all(isinstance(r, dict) for r in results), results
    try:
        assert isinstance(server.parse_result(text), dict)
    except BlenderError:
        assert not results


def main() -> None:
    atheris.Setup(sys.argv, test_one_input)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
