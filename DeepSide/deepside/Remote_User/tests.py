from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from Remote_User import views
from Remote_User.models import ClientRegister_Model, drug_side_effect_prediction


class DrugSideEffectPredictionTests(TestCase):
    def setUp(self):
        views._prediction_cache = None

    def test_requires_a_uid_or_drug_name(self):
        response = self.client.post(reverse('Predict_Drug_Side_Effect_Type'), {
            'Condition1': 'Hypertension',
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Enter a drug name or a dataset UID')
        self.assertEqual(drug_side_effect_prediction.objects.count(), 0)

    def test_matching_dataset_record_explains_rating_scale(self):
        response = self.client.post(reverse('Predict_Drug_Side_Effect_Type'), {
            'uid': 'vho70jcx',
            'Drug_Name': 'Valsartan',
            'Condition1': 'Left Ventricular Dysfunction',
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['score_percent'], 90.0)
        self.assertEqual(response.context['score_label'], 'Average dataset rating')
        self.assertIn('matching dataset rating(s)', response.context['reason'])
        self.assertContains(response, 'does not list specific side effects')
        self.assertEqual(drug_side_effect_prediction.objects.count(), 1)

    def test_unknown_drug_returns_a_model_score_with_caveat(self):
        response = self.client.post(reverse('Predict_Drug_Side_Effect_Type'), {
            'Drug_Name': 'UnlistedExampleMedicine',
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['score_label'], 'Model score')
        self.assertGreaterEqual(response.context['score_percent'], 0)
        self.assertLessEqual(response.context['score_percent'], 100)
        self.assertIn('not calibrated clinical confidence', response.context['score_explanation'])

    def test_profile_page_renders_account_details(self):
        user = ClientRegister_Model.objects.create(
            username='sample-user',
            email='sample@example.com',
            password='not-a-real-password',
            phoneno='5550100',
            country='Exampleland',
            state='North',
            city='Sample City',
            address='1 Sample Street',
            gender='Prefer not to say',
        )
        session = self.client.session
        session['userid'] = user.id
        session.save()

        response = self.client.get(reverse('ViewYourProfile'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Your profile')
        self.assertContains(response, 'sample@example.com')

    def test_csv_load_prefills_first_record_without_running_prediction(self):
        uploaded_file = SimpleUploadedFile(
            'sample.csv',
            b'UID,Drug_Name,Condition,Rating\nsample-uid,Example Drug,Example condition,8\nsecond-uid,Other Drug,Other condition,4\n',
            content_type='text/csv',
        )
        response = self.client.post(reverse('Predict_Drug_Side_Effect_Type'), {
            'action': 'load_csv',
            'data_file': uploaded_file,
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['uid'], 'sample-uid')
        self.assertEqual(response.context['drug_name'], 'Example Drug')
        self.assertEqual(response.context['condition1'], 'Example condition')
        self.assertIn('first data row', response.context['source_message'])
        self.assertEqual(drug_side_effect_prediction.objects.count(), 0)

    def test_assessment_page_offers_sample_data_and_rejects_csv_without_drug_columns(self):
        page = self.client.get(reverse('Predict_Drug_Side_Effect_Type'))
        self.assertContains(page, 'Use sample data')

        uploaded_file = SimpleUploadedFile('invalid.csv', b'Condition,Rating\nExample,5\n', content_type='text/csv')
        response = self.client.post(reverse('Predict_Drug_Side_Effect_Type'), {
            'action': 'load_csv',
            'data_file': uploaded_file,
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'CSV headers must include UID or Drug_Name.')
