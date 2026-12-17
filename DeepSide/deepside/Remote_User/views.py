from django.db.models import Count
from django.db.models import Q
from django.shortcuts import render, redirect, get_object_or_404

import pandas as pd
from sklearn.feature_extraction.text import CountVectorizer
from sklearn.metrics import accuracy_score, confusion_matrix, classification_report
from sklearn.ensemble import VotingClassifier

# Create your views here.
from Remote_User.models import ClientRegister_Model,drug_side_effect_prediction,detection_ratio,detection_accuracy
from sklearn.tree import DecisionTreeClassifier
import os
import threading
from django.conf import settings
from sklearn.linear_model import LogisticRegression

_prediction_cache = None
_prediction_cache_lock = threading.Lock()

def login(request):


    if request.method == "POST" and 'submit1' in request.POST:

        username = request.POST.get('username')
        password = request.POST.get('password')
        try:
            enter = ClientRegister_Model.objects.get(username=username,password=password)
            request.session["userid"] = enter.id

            return redirect('ViewYourProfile')
        except:
            pass

    return render(request,'RUser/login.html')

def Register1(request):

    if request.method == "POST":

            username = request.POST.get('username')
            email = request.POST.get('email')
            password = request.POST.get('password')
            phoneno = request.POST.get('phoneno')
            country = request.POST.get('country')
            state = request.POST.get('state')
            city = request.POST.get('city')
            address = request.POST.get('address')
            gender = request.POST.get('gender')
            ClientRegister_Model.objects.create(username=username, email=email, password=password, phoneno=phoneno,
                                                country=country, state=state, city=city, address=address, gender=gender)
            obj = "Registered Successfully"
            return render(request, 'RUser/Register1.html', {'object': obj})
    else:
        return render(request,'RUser/Register1.html')

def ViewYourProfile(request):
    userid = request.session['userid']
    obj = ClientRegister_Model.objects.get(id= userid)
    return render(request,'RUser/ViewYourProfile.html',{'object':obj})


def Predict_Drug_Side_Effect_Type(request):
    if request.method == "POST":
        if request.POST.get('action') == 'load_csv':
            uploaded_file = request.FILES.get('data_file')
            if not uploaded_file:
                return render(request, 'RUser/Predict_Drug_Side_Effect_Type.html', {
                    'form_error': 'Choose a CSV file before loading data.',
                })
            if uploaded_file.size > 5 * 1024 * 1024:
                return render(request, 'RUser/Predict_Drug_Side_Effect_Type.html', {
                    'form_error': 'The CSV file must be no larger than 5 MB.',
                })

            try:
                sample_df = pd.read_csv(uploaded_file, encoding='latin-1', nrows=1)
            except (pd.errors.EmptyDataError, pd.errors.ParserError, UnicodeDecodeError, ValueError):
                return render(request, 'RUser/Predict_Drug_Side_Effect_Type.html', {
                    'form_error': 'This file could not be read as a CSV. Check the file format and try again.',
                })

            if sample_df.empty:
                return render(request, 'RUser/Predict_Drug_Side_Effect_Type.html', {
                    'form_error': 'The CSV has headers but no data rows.',
                })

            columns = {str(column).strip().lower(): column for column in sample_df.columns}
            uid_column = columns.get('uid')
            drug_column = columns.get('drug_name') or columns.get('drug')
            condition_column = columns.get('condition1') or columns.get('condition')
            if not uid_column and not drug_column:
                return render(request, 'RUser/Predict_Drug_Side_Effect_Type.html', {
                    'form_error': 'CSV headers must include UID or Drug_Name.',
                })

            record = sample_df.iloc[0]

            def csv_text(column):
                if column is None or pd.isna(record[column]):
                    return ''
                return str(record[column]).strip()

            uid = csv_text(uid_column)
            drug_name = csv_text(drug_column)
            condition1 = csv_text(condition_column)
            if not uid and not drug_name:
                return render(request, 'RUser/Predict_Drug_Side_Effect_Type.html', {
                    'form_error': 'The first CSV record has neither a UID nor a drug name.',
                })

            return render(request, 'RUser/Predict_Drug_Side_Effect_Type.html', {
                'uid': uid,
                'drug_name': drug_name,
                'condition1': condition1,
                'source_message': 'Loaded the first data row from {}. Review the fields, then generate an assessment.'.format(
                    uploaded_file.name
                ),
            })

        uid = (request.POST.get('uid') or '').strip()
        drug_name = (request.POST.get('Drug_Name') or '').strip()
        condition1 = (request.POST.get('Condition1') or '').strip()

        if not uid and not drug_name:
            return render(request, 'RUser/Predict_Drug_Side_Effect_Type.html', {
                'uid': uid,
                'drug_name': drug_name,
                'condition1': condition1,
                'form_error': 'Enter a drug name or a dataset UID to run a prediction.',
            })

        dataset_path = os.path.join(settings.BASE_DIR, 'Datasets.csv')
        df = pd.read_csv(dataset_path, encoding='latin-1')

        val = None
        score_percent = None
        score_label = ''
        score_explanation = ''
        reason = ''

        matched = df
        if uid:
            uid_match = matched[matched['UID'].astype(str).str.strip().str.lower() == uid.lower()]
            matched = uid_match
        if drug_name:
            drug_match = matched[matched['Drug_Name'].astype(str).str.strip().str.lower() == drug_name.lower()]
            matched = drug_match

        if not matched.empty:
            rating = pd.to_numeric(matched['Rating'], errors='coerce').dropna()
            if not rating.empty:
                val = 'High Side Effect Found' if rating.mean() > 7 else 'Low Side Effect Found'
                score_percent = round(float(rating.mean()) * 10, 1)
                score_label = 'Average dataset rating'
                score_explanation = (
                    'Mean historical rating expressed as a percentage of the 10-point scale; '
                    'this is not a probability or personal health-risk estimate.'
                )
                mean_rating = float(rating.mean())
                reason = (
                    'Based on {} matching dataset rating(s), the mean was {:.1f}/10. '
                    'The project labels a mean above 7/10 as high and 7/10 or below as low.'
                ).format(len(rating), mean_rating)

        if val is None:
            if not drug_name:
                return render(request, 'RUser/Predict_Drug_Side_Effect_Type.html', {
                    'uid': uid,
                    'drug_name': drug_name,
                    'condition1': condition1,
                    'form_error': (
                        'That UID was not found in the dataset. Enter a drug name to run '
                        'the model-based estimate.'
                    ),
                })

            global _prediction_cache
            with _prediction_cache_lock:
                if _prediction_cache is None:
                    df['Results'] = pd.to_numeric(df['Rating'], errors='coerce').apply(
                        lambda rating: 1 if rating >= 8 else 0
                    )
                    cv = CountVectorizer(lowercase=True, strip_accents='unicode')
                    X = cv.fit_transform(df['Drug_Name'].fillna('').astype(str))
                    model = LogisticRegression(max_iter=200, solver='lbfgs')
                    model.fit(X, df['Results'])
                    _prediction_cache = (cv, model)

                cv, model = _prediction_cache

            features = cv.transform([drug_name])
            prediction = int(model.predict(features)[0])
            val = 'High Side Effect Found' if prediction == 1 else 'Low Side Effect Found'
            class_index = list(model.classes_).index(prediction)
            score_percent = round(float(model.predict_proba(features)[0][class_index]) * 100, 1)
            score_label = 'Model score'
            score_explanation = (
                'Name-only classifier score for this label. It is not calibrated clinical '
                'confidence or an individual probability of experiencing side effects.'
            )
            reason = (
                'No exact UID/drug record was available. The project classifier uses the drug '
                'name alone and was trained to label dataset ratings of 8 or higher as high.'
            )

        drug_side_effect_prediction.objects.create(
            uid=uid,
            Drug_Name=drug_name,
            Condition1=condition1,
            Prediction=val,
        )

        return render(request, 'RUser/Predict_Drug_Side_Effect_Type.html', {
            'objs': val,
            'is_high': val.startswith('High'),
            'score_percent': score_percent,
            'score_label': score_label,
            'score_explanation': score_explanation,
            'reason': reason,
            'uid': uid,
            'drug_name': drug_name,
            'condition1': condition1,
            'has_result': True,
        })

    return render(request, 'RUser/Predict_Drug_Side_Effect_Type.html')



