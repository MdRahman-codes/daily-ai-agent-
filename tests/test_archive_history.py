import unittest
import archive_history


class ArchiveHistoryTests(unittest.TestCase):
    def test_never_duplicate_facts_or_papers(self):
        prev={"facts":["প্রথম তথ্য"],"papers":["https://arxiv.org/abs/1"],"businesses":["আগের ব্যবসা"]}
        daily={"facts":[{"claim":"প্রথম তথ্য"},{"claim":"নতুন তথ্য"}],
               "research_paper":{"url":"https://arxiv.org/abs/2"},
               "business_idea":{"title":"নতুন ব্যবসা"}}
        result=archive_history.append_history(prev,daily)
        self.assertEqual(result["facts"],["প্রথম তথ্য","নতুন তথ্য"])
        self.assertEqual(len(result["papers"]),2)
        self.assertEqual(len(result["businesses"]),2)

    def test_history_is_bounded(self):
        prior={"facts":[str(n) for n in range(150)],"papers":[],"businesses":[]}
        data={"facts":[{"claim":"একটি নতুন তথ্য"},{"claim":"আরেকটি তথ্য"}],
              "research_paper":{"url":"https://arxiv.org/abs/4"},
              "business_idea":{"title":"ব্যবসা"}}
        self.assertEqual(len(archive_history.append_history(prior,data)["facts"]),120)


if __name__=="__main__":
    unittest.main()
