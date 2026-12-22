<?php

namespace App\Http\Requests;

use Illuminate\Foundation\Http\FormRequest;
use Illuminate\Validation\Rule;

class LayoutRequest extends FormRequest
{
    /**
     * Determine if the user is authorized to make this request.
     *
     * @return bool
     */
    public function authorize()
    {
        return true;
    }

    /**
     * Get the validation rules that apply to the request.
     *
     * @return array
     */
    public function rules()
    {
        return [
            'name' => ['required', 'max:64'],
            'type' => ['required', Rule::in([
                'Sadum', 'Harungguan', 'Puca', 'Freeform Songket', 'Freeform Ikat', 'Misc', 'ATBM' 
            ])],
            'metadata' => ['required'],
            // 'thumbnail' => ['required', 'image:jpeg,png,jpg,gif,svg'],
        ];
    }
}
