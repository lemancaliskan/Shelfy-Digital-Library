"""Local-only organization tests with synthetic records."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock
from data_manager import JSONManager, filter_books
from organization import series_groups, collection_groups, organization_match
from backup_manager import make_backup, restore_backup


class OrganizationTests(TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        patch = mock.patch('data_manager.get_base_path', return_value=self.temp.name)
        patch.start()
        self.addCleanup(patch.stop)
        self.db = JSONManager()

    def add(self, title, series='', number=0, status='unread', **extra):
        self.db.add_book(title, 'Yazar', '', None, '', '', '', '', True, status, series=series, series_number=number, **extra)
        return self.db.get_all_books()[-1]['id']

    def test_grouping_order_missing_and_unknown_total(self):
        a = self.add('Third', 'Işık', 3)
        b = self.add('First', ' ışık ', 1, 'read')
        c = self.add('Bonus', 'Işık')
        self.add('Unrelated')
        group, = series_groups(self.db.get_all_books())
        self.assertEqual([x['id'] for x in group['books']], [b,a,c])
        self.assertEqual(group['missing'], (2,))
        self.assertEqual(group['total'], 0)
        self.assertEqual(group['read'], 1)
        self.assertEqual(group['next_book']['id'], a)
        self.assertTrue(organization_match(group, 'isik yazar'))
        self.assertEqual([x['id'] for x in filter_books(self.db.get_all_books(), scope=('series','IŞIK'),sort_by='sort_series')],[b,a,c])

    def test_no_invented_completion_or_duplicate_number_count(self):
        self.add('A', 'S', 1, 'read')
        self.add('Edition', 'S', 1, 'read')
        group, = series_groups(self.db.get_all_books())
        self.assertEqual(group['state'], 'recorded_read')
        self.db.set_series_length('S', 2)
        group, = series_groups(self.db.get_all_books(), self.db.get_series_lengths())
        self.assertEqual(group['missing'], (2,))
        self.assertNotEqual(group['state'], 'complete')
        self.add('B','S',2,'read')
        group, = series_groups(self.db.get_all_books(), self.db.get_series_lengths())
        self.assertEqual(group['state'], 'complete')

    def test_length_validation_and_backup(self):
        self.add('A','S',3)
        self.db.set_series_length('S',5)
        file = Path(self.db.db_path)
        before = file.read_bytes()
        for invalid in (-1,2,True,10001):
            with self.assertRaises(ValueError):
                self.db.set_series_length('S',invalid)
            self.assertEqual(file.read_bytes(),before)
        archive = Path(self.temp.name)/'series.zip'
        make_backup(self.db, archive)
        self.db.set_series_length('S',0)
        self.assertEqual(self.db.get_series_lengths(),{})
        restore_backup(self.db, archive)
        self.assertEqual(self.db.get_series_lengths(),{'s':5})

    def test_rename_recovery_and_smart_rules(self):
        a = self.add('A','S',1)
        b = self.add('B','S',2)
        self.db.delete_book(b)
        self.db.save_smart_collection('Series match',{'series':'s'})
        self.db.set_series_length('S',4)
        self.assertTrue(self.db.rename_series('S','New'))
        self.assertEqual(self.db.get_all_books()[0]['series'],'New')
        self.assertEqual(self.db.get_deleted_books()[0]['series'],'New')
        self.assertEqual(self.db.get_smart_collections()[0]['rules'],{'series':'New'})
        self.assertEqual(self.db.get_series_lengths(),{'new':4})
        self.db.restore_deleted([b])
        self.assertEqual({x['id'] for x in self.db.get_all_books()},{a,b})

    def test_merge_requires_explicit_choice_and_preserves_metadata(self):
        a = self.add('A','First',1,tags=['kept'])
        b = self.add('B','Second',2)
        self.db.set_series_length('First',4)
        self.db.set_series_length('Second',3)
        before = Path(self.db.db_path).read_bytes()
        with self.assertRaises(ValueError):
            self.db.rename_series('First','Second')
        self.assertEqual(Path(self.db.db_path).read_bytes(),before)
        self.assertTrue(self.db.rename_series('First','Second',merge=True))
        books = self.db.get_all_books()
        self.assertEqual([x['id'] for x in books],[a,b])
        self.assertEqual([x['series_number'] for x in books],[1,2])
        self.assertEqual(books[0]['tags'],['kept'])
        self.assertEqual(self.db.get_series_lengths(),{'second':4})

    def test_collection_groups_manual_smart_empty_and_live_counts(self):
        self.db.add_custom_list('Mine')
        self.db.add_custom_list('Empty')
        a = self.add('A','S',1,'read',collection='Mine')
        b = self.add('B','S',2)
        self.db.save_smart_collection('Read',{'reading_status':'read'})
        def groups():
            return collection_groups(self.db.get_all_books(), self.db.get_custom_lists(),self.db.get_smart_collections())
        self.assertEqual([len(g['books']) for g in groups()],[1,0,1])
        self.db.bulk_update([a,b],collection='Mine')
        self.assertEqual([len(g['books']) for g in groups()],[2,0,1])
        self.assertEqual(len(self.db.get_all_books()),2)

    def test_inconsistent_declared_length_is_flagged_not_complete(self):
        a=self.add('A','S',1,'read')
        self.db.set_series_length('S',1)
        self.db.update_book(a,{'series_number':2})
        group,=series_groups(self.db.get_all_books(),self.db.get_series_lengths())
        self.assertTrue(group['inconsistent'])
        self.assertNotEqual(group['state'],'complete')
