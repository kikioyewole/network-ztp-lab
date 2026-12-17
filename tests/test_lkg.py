import unittest

import deploy


class FakeConn:
    def __init__(self, replies, listing="-rw- 3600 lkg.cfg"):
        self.replies = list(replies)
        self.listing = listing
        self.sent = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def send_command_timing(self, command, **kwargs):
        self.sent.append(command)
        return self.replies.pop(0)

    def send_command(self, command, **kwargs):
        self.sent.append(command)
        return self.listing


def switch_with(conn):
    sw = deploy.Switch.__new__(deploy.Switch)
    sw._connect = lambda: conn
    return sw


class SaveLkg(unittest.TestCase):
    def test_copy_without_prompts(self):
        conn = FakeConn(["[OK - 3600 bytes]"])
        switch_with(conn).save_lkg()
        self.assertEqual(conn.sent, ["copy running-config flash:lkg.cfg",
                                     "dir flash:lkg.cfg"])

    def test_filename_and_overwrite_prompts_are_answered(self):
        conn = FakeConn(["Destination filename [lkg.cfg]?",
                         "%Warning: file exists. Do you want to over write? [confirm]",
                         "[OK - 3600 bytes]"])
        switch_with(conn).save_lkg()
        self.assertEqual(conn.sent.count(""), 2)

    def test_prompts_that_never_end_are_bounded(self):
        conn = FakeConn(["?", "?", "?", "?"])
        switch_with(conn).save_lkg()
        self.assertEqual(conn.sent.count(""), 3)

    def test_a_missing_file_raises(self):
        conn = FakeConn(["[OK]"], listing="%Error opening flash:lkg.cfg (No such file)")
        with self.assertRaises(RuntimeError):
            switch_with(conn).save_lkg()


if __name__ == "__main__":
    unittest.main()
