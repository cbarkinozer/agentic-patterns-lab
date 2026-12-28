"""Environment-only checks; policy never receives this state channel."""
import asyncio
import unittest
from playwright.async_api import async_playwright
from run import instrument


class VariantRulesTest(unittest.TestCase):
    def test_reversed_inputs_and_lethal_edges_match_briefs(self):
        async def check():
            async with async_playwright() as pw:
                browser=await pw.chromium.launch(headless=True,args=['--mute-audio'])
                try:
                    page=await browser.new_page()
                    for name,expected in [('snake',-16),('snake_reverse',16)]:
                        await page.set_content(instrument(name,19))
                        dx=await page.evaluate('''() => {
                            snake.dx=0; snake.dy=16;
                            document.dispatchEvent(new KeyboardEvent('keydown',{keyCode:37,which:37}));
                            return snake.dx;
                        }''')
                        self.assertEqual(dx,expected,name)
                    for name,expected_x,expected_failures in [('snake',0,0),('snake_edges',160,1)]:
                        await page.set_content(instrument(name,19))
                        result=await page.evaluate('''() => {
                            window.requestAnimationFrame=()=>0;
                            snake.x=384;snake.y=160;snake.dx=16;snake.dy=0;snake.cells=[];
                            window.__bench.failures=0;count=3;loop();
                            return {x:snake.x,failures:window.__bench.failures};
                        }''')
                        self.assertEqual(result,{'x':expected_x,'failures':expected_failures},name)
                finally:
                    await browser.close()
        asyncio.run(check())


if __name__=='__main__':
    unittest.main(verbosity=2)
