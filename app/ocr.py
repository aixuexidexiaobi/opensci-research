"""Use installed Windows OCR languages. Keep the original PDF and text layer intact."""
import asyncio
import re

from fastapi import HTTPException


def languages():
    try:
        from winrt.windows.media.ocr import OcrEngine
        return [lang.language_tag for lang in OcrEngine.available_recognizer_languages]
    except (ImportError, OSError, RuntimeError):
        return []


def clean_lines(lines):
    # Windows may insert one space between each Han character.
    return '\n'.join(re.sub(r'(?<=[\u3400-\u9fff]) +(?=[\u3400-\u9fff，。；：！？])', '', line)
                     for line in lines).strip()


async def recognize(raw, number, language):
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.graphics.imaging import BitmapDecoder
    from winrt.windows.data.pdf import PdfDocument, PdfPageRenderOptions
    from winrt.windows.storage.streams import InMemoryRandomAccessStream, DataWriter
    from winrt.windows.globalization import Language

    engine = OcrEngine.try_create_from_language(Language(language))
    if not engine:
        raise HTTPException(422, '所选 Windows OCR 语言不可用。')
    with InMemoryRandomAccessStream() as stream:
        with DataWriter(stream) as writer:
            writer.write_bytes(raw)
            await writer.store_async()
            writer.detach_stream()
        stream.seek(0)
        pdf = await PdfDocument.load_from_stream_async(stream)
        with pdf.get_page(number-1) as page, InMemoryRandomAccessStream() as output:
            opts = PdfPageRenderOptions()
            limit = min(2700, OcrEngine.max_image_dimension)
            ratio = min(2.5, limit/max(page.size.width, page.size.height))
            opts.destination_width = max(1, int(page.size.width*ratio))
            opts.destination_height = max(1, int(page.size.height*ratio))
            await page.render_to_stream_async(output, opts)
            output.seek(0)
            decoder = await BitmapDecoder.create_async(output)
            with await decoder.get_software_bitmap_async() as bitmap:
                result = await engine.recognize_async(bitmap)
                return clean_lines(line.text for line in result.lines)


def read_page(raw, number, language):
    if language not in languages():
        raise HTTPException(422, '未安装此识别语言，请在 Windows 语言设置中安装对应 OCR 组件。')
    try:
        return asyncio.run(recognize(raw, number, language))
    except (ImportError, OSError, RuntimeError, ValueError, ZeroDivisionError):
        raise HTTPException(422, 'Windows 未能识别此页，请检查 PDF、页码和语言包。') from None
