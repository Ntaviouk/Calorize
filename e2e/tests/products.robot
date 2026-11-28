*** Settings ***
Documentation     Own products: create, edit, search, delete.
Resource          ../resources/products.resource
Resource          ../resources/diary.resource
Suite Setup       Open Mobile Browser
Suite Teardown    Close Browser
Test Setup        Start As Onboarded User    /products
Test Teardown     End Test Session
Force Tags        products

*** Test Cases ***
An Own Product Should Be Created Edited And Found By Search
    Tid Should Be Visible    products-empty
    Click Tid    products-add
    Fill Product Form    Домашня гранола    420    9    14    58
    Save Product Form
    Product Should Be Listed    Домашня гранола
    ${mine}=    Api Get    /api/products/mine
    Should Be Equal As Numbers    ${mine}[0][per100][calories]    420
    Click Tid    product-edit
    Fill Tid    pf-title    Домашня гранола з горіхами
    Fill Tid    pf-calories    450
    Save Product Form
    Product Should Be Listed    Домашня гранола з горіхами
    Fill Tid    products-search    гранола
    Wait For Elements State    css=[data-testid="product-row-title"]:has-text("з горіхами")    visible    timeout=10s
    ${mine}=    Api Get    /api/products/mine
    Should Be Equal As Numbers    ${mine}[0][per100][calories]    450

An Own Product Should Be Usable From The Diary Search
    ${body}=    Create Dictionary    title=Унікальний йогурт Тест
    ...    per100=${{ {'calories': 80, 'proteins': 5, 'fats': 3, 'carbohydrates': 8} }}
    Api Post    /api/products    ${body}
    Open Diary
    Open Meal    3
    Search Product In Meal    унікальний
    Wait For Elements State    css=[data-testid="search-result"]:has-text("Унікальний йогурт")    visible    timeout=10s
    Add Searched Product    250
    Entry Should Be Listed    Унікальний йогурт
    Eaten Calories Should Be    200

An Own Product Should Be Deleted After Confirmation
    ${body}=    Create Dictionary    title=Тимчасовий продукт
    ...    per100=${{ {'calories': 10} }}
    Api Post    /api/products    ${body}
    Reload
    Product Should Be Listed    Тимчасовий продукт
    Click Tid    product-delete
    Tid Should Be Visible    confirm-dialog
    Click Tid    confirm-cancel
    Product Should Be Listed    Тимчасовий продукт
    Click Tid    product-delete
    Click Tid    confirm-ok
    Product Should Not Be Listed    Тимчасовий продукт
    ${mine}=    Api Get    /api/products/mine
    Length Should Be    ${mine}    0
