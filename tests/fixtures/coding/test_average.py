import unittest
from average import average

class AverageTests(unittest.TestCase):
    def test_empty(self): self.assertEqual(average([]), 0)
    def test_fractional(self): self.assertEqual(average([1, 2]), 1.5)
    def test_negative(self): self.assertEqual(average([-1, -2]), -1.5)
    def test_exact(self): self.assertEqual(average([2, 4, 6]), 4)

if __name__ == "__main__": unittest.main()
