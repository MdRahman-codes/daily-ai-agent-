import unittest
from unittest.mock import patch

import requests
import notify


class NotifyTests(unittest.TestCase):
    def test_daily_messages_are_in_bangla(self):
        content = {
            'date_bn': 'বৃহস্পতিবার, ২৬ নভেম্বর ২০২৬',
            'business_idea': {'title': 'দোকান', 'overview': 'বাংলা বিবরণ',
                              'target_customer': 'স্থানীয় ক্রেতা', 'revenue_model': 'পণ্য বিক্রি',
                              'demand_reason': 'চাহিদা রয়েছে', 'startup_cost_myr_min': 1000,
                              'startup_cost_myr_max': 1200,
                              'illustrative_monthly_roi_percent': 7.5,
                              'illustrative_monthly_net_profit_myr': 75,
                              'student_pass_warning_bn': 'অনুমতি ছাড়া ব্যবসা নয়'},
            'research_paper': {'title': 'English paper title', 'title_bn': 'গবেষণার বাংলা শিরোনাম',
                               'url': 'https://arxiv.org/abs/1234.5678',
                               'summary': {'overview': 'বাংলা গবেষণার সারাংশ', 'field': 'সাইবার নিরাপত্তা',
                                           'problem_bn': 'সমস্যার ব্যাখ্যা', 'method_bn': 'গবেষণার পদ্ধতি',
                                           'key_findings': ['প্রথম শেখা', 'দ্বিতীয় শেখা', 'তৃতীয় শেখা'],
                                           'example_bn': 'একটি কাল্পনিক উদাহরণ', 'student_takeaway_bn': 'শিক্ষার্থীর শেখার বিষয়'}},
            'facts': [{'claim': 'প্রথম তথ্য', 'explanation': 'প্রথম ব্যাখ্যা'},
                      {'claim': 'দ্বিতীয় তথ্য', 'explanation': 'দ্বিতীয় ব্যাখ্যা'}],
            'learning': {
              'fact_topics': ['দেহ', 'মহাকাশ'],
              'sentence_structure': {'pattern_en': 'I feel like + V-ing', 'meaning_bn': 'ইচ্ছে হচ্ছে',
                  'concept_bn': 'ক্রিয়ার পরে -ing বসে', 'example_en': 'I feel like studying.',
                  'example_bn': 'আমার পড়তে ইচ্ছে হচ্ছে'},
              'phrase': {'text_en':'Over the moon','meaning_bn':'খুব আনন্দিত',
                  'concept_bn':'খুব খুশির সময় বলি','example_en':'I am over the moon.',
                  'example_bn':'আমি খুব খুশি'},
              'cybersecurity_words': [
                  {'word_en':'Firewall','meaning_bn':'সুরক্ষা প্রাচীর','concept_bn':'ট্রাফিক নিয়ন্ত্রণ'},
                  {'word_en':'Malware','meaning_bn':'ক্ষতিকর সফটওয়্যার','concept_bn':'সিস্টেমের ক্ষতি করে'}]
            }
        }
        messages = notify.build_messages(content)
        self.assertEqual(len(messages), 3)
        self.assertIn('৭.৫%', messages[0])
        self.assertIn('RM', messages[0])
        self.assertIn('শিক্ষার্থী', messages[0])
        self.assertIn('গবেষকেরা কীভাবে', messages[1])
        self.assertIn('I feel like + V-ing', messages[2])
        self.assertIn('Over the moon', messages[2])
        self.assertIn('Firewall', messages[2])
        self.assertIn('Malware', messages[2])
        self.assertIn('গবেষণার বাংলা শিরোনাম', messages[1])
        self.assertNotIn('English paper title', messages[1])
        self.assertNotIn('Adhuri', ''.join(messages))
        self.assertNotIn('Open briefing', ''.join(messages))

    def test_ringgit_message_and_learning(self):
        data = {
          'date_bn':'মঙ্গলবার, ১ ডিসেম্বর ২০২৬',
          'business_idea':{'title':'ক্যাম্পাসের বই-সেবা',
              'overview':'কম খরচে পরিকল্পনা', 'target_customer':'শিক্ষার্থী',
              'demand_reason':'পড়ার চাহিদা', 'validation_plan':'বিনামূল্যে বাজার যাচাই',
              'risks':'অনুমতির সমস্যা', 'startup_cost_myr_min':100,
              'startup_cost_myr_max':120, 'student_pass_warning_bn':'লিখিত অনুমতি ছাড়া নয়'},
          'research_paper':{'title_bn':'সাইবার নিরাপত্তা গবেষণা',
              'url':'https://arxiv.org/abs/1',
              'summary':{'overview':'গবেষণার সারাংশ','problem_bn':'সমস্যা','method_bn':'পদ্ধতি',
                         'key_findings':['এক','দুই','তিন'],'example_bn':'কাল্পনিক উদাহরণ',
                         'student_takeaway_bn':'শিক্ষা','limitations':'সীমাবদ্ধতা'}},
          'facts':[{'claim':'প্রথম','explanation':'ব্যাখ্যা'}, {'claim':'দ্বিতীয়','explanation':'ব্যাখ্যা'}],
          'learning':{'fact_topics':['খাবার','মহাকাশ'],
              'sentence_structure':{'pattern_en':'I feel like + V-ing'},
              'phrase':{'text_en':'Over the moon'},
              'cybersecurity_words':[{'word_en':'Firewall','meaning_bn':'সুরক্ষা','concept_bn':'নিয়ন্ত্রণ'},
                                     {'word_en':'Malware','meaning_bn':'ক্ষতিকর','concept_bn':'ক্ষতি'}]}
        }
        messages=notify.build_messages(data)
        self.assertEqual(len(messages),3)
        self.assertTrue(all(len(m) < 3900 for m in messages))
        self.assertIn('RM',messages[0])
        self.assertIn('লিখিত অনুমতি',messages[0])
        self.assertIn('I feel like + V-ing',messages[2])

    @patch('notify.time.sleep')
    @patch('notify.requests.post')
    def test_http_500_does_not_retry_ambiguously_delivered_message(self, post, sleep):
        from unittest.mock import Mock
        failed=Mock(ok=False,status_code=500)
        failed.json.return_value={'ok':False,'error_code':500}
        post.return_value=failed
        with self.assertRaises(notify.AmbiguousSendFailure):
            notify.send_message('https://api.telegram.org/botFAKE/sendMessage','1','hello')
        self.assertEqual(post.call_count,1)
        sleep.assert_not_called()

    @patch('notify.requests.post')
    def test_http_400_is_permanent_failure(self, post):
        from unittest.mock import Mock
        failed=Mock(ok=False,status_code=400)
        failed.json.return_value={'ok':False,'error_code':400}
        post.return_value=failed
        with self.assertRaises(notify.PermanentSendFailure):
            notify.send_message('https://api.telegram.org/botFAKE/sendMessage','1','hello')

    @patch('notify.requests.post')
    def test_success_without_message_id_is_unsafe(self, post):
        from unittest.mock import Mock
        incomplete=Mock(ok=True,status_code=200)
        incomplete.json.return_value={'ok':True}
        post.return_value=incomplete
        with self.assertRaises(notify.AmbiguousSendFailure):
            notify.send_message('https://api.telegram.org/botFAKE/sendMessage','1','hello')

    def test_early_message_waits_until_exactly_seven(self):
        from datetime import datetime, timezone, timedelta
        bdt = timezone(timedelta(hours=6))
        sleep_seconds = []
        notify.enforce_automatic_morning_window(
            datetime(2026, 12, 11, 6, 57, 30, tzinfo=bdt),
            sleep_fn=sleep_seconds.append)
        self.assertEqual(sleep_seconds, [150.0])

    def test_after_seven_before_seven_thirty_sends_immediately(self):
        from datetime import datetime, timezone, timedelta
        bdt = timezone(timedelta(hours=6))
        with patch("notify.time.sleep") as sleeper:
            notify.enforce_automatic_morning_window(
                datetime(2026, 12, 11, 7, 12, tzinfo=bdt))
            sleeper.assert_not_called()

    def test_automatic_delivery_after_0730_is_blocked(self):
        from datetime import datetime, timezone, timedelta
        bdt = timezone(timedelta(hours=6))
        with self.assertRaisesRegex(RuntimeError, "outside"):
            notify.enforce_automatic_morning_window(
                datetime(2026, 12, 11, 7, 30, tzinfo=bdt))

    def test_safe_text_escapes_html(self):
        self.assertEqual(notify.safe_text('<hello & "world">'), '&lt;hello &amp; &quot;world&quot;&gt;')

    @patch('notify.time.sleep')
    @patch('notify.requests.post')
    def test_retry_on_429(self, post, sleep):
        from unittest.mock import Mock
        throttled = Mock(ok=False, status_code=429)
        throttled.json.return_value = {"ok": False, "error_code": 429, "parameters": {"retry_after": 1}}
        success = Mock(ok=True, status_code=200)
        success.json.return_value = {"ok": True, "result": {"message_id": 456}}
        post.side_effect = [throttled, success]
        notify.send_message('https://api.telegram.org/botFAKE/sendMessage', '1', 'hello')
        self.assertEqual(post.call_count, 2)
        sleep.assert_called_once_with(1)

    @patch('notify.requests.post')
    def test_daily_sms_has_no_inline_button(self, post):
        from unittest.mock import Mock
        response = Mock(ok=True, status_code=200)
        response.json.return_value = {"ok": True, "result": {"message_id": 123}}
        post.return_value = response
        notify.send_message('https://api.telegram.org/botFAKE/sendMessage', '1', 'demo')
        payload = post.call_args.kwargs['json']
        self.assertNotIn('reply_markup', payload)
        self.assertEqual(payload['text'], 'demo')

    @patch('notify.requests.post')
    def test_do_not_truncate_html(self, post):
        with self.assertRaisesRegex(RuntimeError, "too long"):
            notify.send_message('https://api.telegram.org/botFAKE/sendMessage', '1', '<b>' + 'x' * 4000 + '</b>')
        post.assert_not_called()

    @patch('notify.requests.post')
    def test_network_error_does_not_print_bot_token(self, post):
        secret = 'FAKE_TEST_TOKEN_DO_NOT_USE'
        post.side_effect = requests.ConnectionError(f'failed URL bot{secret}/sendMessage')
        with self.assertRaises(RuntimeError) as caught:
            notify.send_message('https://api.telegram.org/bot' + secret + '/sendMessage', '1', 'hello')
        self.assertNotIn(secret, str(caught.exception))


if __name__ == '__main__':
    unittest.main()
