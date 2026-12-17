from django.test import TestCase
from django.urls import reverse


class ServiceProviderPagesTests(TestCase):
    def test_service_provider_login_page_uses_updated_design(self):
        response = self.client.get(reverse('serviceproviderlogin'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Provider sign in')
        self.assertContains(response, 'Research &amp; service console')

    def test_empty_provider_pages_render_with_console_navigation(self):
        empty_states = {
            'View_Remote_Users': 'There are no registered users yet.',
            'View_Predicted_Drug_Side_Effect_Type': 'No assessments have been submitted yet.',
            'View_Predicted_Drug_Side_Effect_Type_Ratio': 'There are no saved assessments to summarize.',
        }

        for page_name, empty_message in empty_states.items():
            with self.subTest(page=page_name):
                response = self.client.get(reverse(page_name))
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, 'Research &amp; service console')
                self.assertContains(response, empty_message)

    def test_chart_views_render_even_when_no_chart_data_exists(self):
        chart_urls = (
            reverse('charts', args=['line']),
            reverse('charts1', args=['line']),
            reverse('likeschart', args=['bar']),
        )

        for chart_url in chart_urls:
            with self.subTest(url=chart_url):
                response = self.client.get(chart_url)
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, 'No data is available for this chart yet.')
