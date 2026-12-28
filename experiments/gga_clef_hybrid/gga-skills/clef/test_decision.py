import io
import time
import unittest
from PIL import Image
from decision_backend import ClefDecision


class DecisionTest(unittest.TestCase):
    def image(self):
        stream=io.BytesIO()
        Image.new('RGB',(750,585)).save(stream,format='PNG')
        return stream.getvalue()

    def test_real_request_shape_and_action_mapping(self):
        observed=[]
        def systemone(model,processor,request,max_length):
            observed.append(request)
            return {'answers':{'action':{'choice':'left','confidence':0.8}},'usage':{'output_tokens':0}}
        engine=ClefDecision((None,None,systemone),'brief')
        action,event=engine.infer([self.image(),self.image()])
        self.assertEqual(action,'hold ArrowLeft')
        self.assertEqual(len(observed[0]['images']),2)
        self.assertLessEqual(max(observed[0]['images'][0].size),384)
        self.assertEqual(observed[0]['questions']['action']['type'],'choice')
        self.assertEqual(event['usage']['output_tokens'],0)
        engine.close()

    def test_pending_worker_does_not_block_and_stale_output_is_discarded(self):
        def slow(*args,**kwargs):
            time.sleep(0.05)
            return {'answers':{'action':{'choice':'wait','confidence':0.5}}}
        engine=ClefDecision((None,None,slow),'brief',max_age=1)
        start=time.monotonic()
        self.assertIsNone(engine.poll(0,[self.image()]))
        self.assertLess(time.monotonic()-start,0.04)
        engine.future.result()
        self.assertIsNone(engine.poll(2,[self.image()]))
        self.assertEqual(engine.events[-1]['status'],'stale')
        engine.close()

    def test_errors_release_input_and_stop_after_three(self):
        def broken(*args,**kwargs):
            raise RuntimeError('inference failed')
        engine=ClefDecision((None,None,broken),'brief')
        for i in range(3):
            engine.poll(i*2,[self.image()])
            try:engine.future.result()
            except RuntimeError:pass
            self.assertEqual(engine.poll(i*2+1,[self.image()]),'wait 100')
        self.assertTrue(engine.disabled)
        self.assertIsNone(engine.future)
        engine.close()


if __name__=='__main__':
    unittest.main(verbosity=2)
