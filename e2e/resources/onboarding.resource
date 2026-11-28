*** Settings ***
Documentation     Page object: the four onboarding steps (AI key + model, profile, goal, plan).
Resource          common.resource

*** Keywords ***
Choose Ai Provider
    [Arguments]    ${provider}
    Click Tid    provider-${provider}
    Click Tid    onb-next

Enter Api Key
    [Arguments]    ${key}
    Fill Tid    api-key-input    ${key}
    Click Tid    onb-next

Choose Ai Model
    [Arguments]    ${model}
    Click Tid    model-${model}
    Click Tid    onb-next

Complete The Ai Assistant Step
    Choose Ai Provider    anthropic
    Enter Api Key    ${VALID_KEY}
    Choose Ai Model    claude-haiku-5-5
    Path Should Be    /onboarding/profile

Fill Profile Basics
    [Arguments]    ${height}=180    ${sex}=male    ${year}=1995    ${weight}=85
    Fill Tid    profile-height    ${height}
    Select Options By    ${{ 'css=[data-testid="profile-sex"]' }}    value    ${sex}
    Select Options By    ${{ 'css=[data-testid="birth-year"]' }}    value    ${year}
    Select Options By    ${{ 'css=[data-testid="birth-month"]' }}    value    5
    Select Options By    ${{ 'css=[data-testid="birth-day"]' }}    value    15
    Fill Tid    current-weight    ${weight}
    Press Keys    ${{ 'css=[data-testid="current-weight"]' }}    Tab
    Click Tid    activity-act2
    # the form autosaves (debounced); give it a moment before moving on
    Sleep    700ms

Continue To The Next Step
    Click Tid    onb-next

Choose A Goal
    [Arguments]    ${goal}=lose    ${target}=75
    Click Tid    goal-${goal}
    Fill Tid    target-weight    ${target}
    Press Keys    ${{ 'css=[data-testid="target-weight"]' }}    Tab
    Sleep    700ms

Plan Numbers Should Be Shown
    Tid Should Be Visible    plan-kcal
    ${kcal}=    Text Of Tid    plan-kcal
    Should Match Regexp    ${kcal}    ^\\d[\\d\\s\\u00a0,.]*$
    FOR    ${macro}    IN    protein    fat    carbs
        ${text}=    Text Of Tid    plan-${macro}
        Should Match Regexp    ${text}    \\d+
    END
    RETURN    ${kcal}

Digits Of
    [Arguments]    ${text}
    ${digits}=    Evaluate    ''.join(ch for ch in $text if ch.isdigit())
    RETURN    ${digits}
